import asyncio
import hashlib
import json
import logging
import math
import subprocess
import time

from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import edge_tts

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


API_VERSION = "1.1.0"
TIMING_SCHEMA_VERSION = "1.0"
TICKS_PER_SECOND = 10_000_000
MAX_BOUNDARY_OVERRUN = 0.150

OUTPUT_ROOT = Path("/output")

app = FastAPI(
    title="AI Video Studio TTS Service",
    version=API_VERSION
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("video-tts")

tts_semaphore = asyncio.Semaphore(2)

active_requests = set()


# =====================================================
# REQUEST SCHEMA
# =====================================================

class TTSRequest(BaseModel):

    productionId: str = Field(
        pattern=r"^video-[0-9]+$"
    )

    sceneId: str = Field(
        pattern=r"^S[0-9]{3,}$"
    )

    narration: str = Field(
        min_length=1,
        max_length=20000
    )

    voice: str = Field(
        pattern=r"^[A-Za-z0-9-]+Neural$"
    )

    rate: str = Field(
        default="+0%",
        pattern=r"^[+-][0-9]{1,2}%$"
    )

    pitch: str = Field(
        default="+0Hz",
        pattern=r"^[+-][0-9]{1,2}Hz$"
    )


# =====================================================
# AUDIO UTILITIES
# =====================================================

def measure_audio_duration(path: Path) -> float:

    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path)
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30
    )

    metadata = json.loads(result.stdout)

    duration = float(
        metadata["format"]["duration"]
    )

    if not math.isfinite(duration) or duration <= 0:

        raise ValueError("Invalid audio duration.")

    return duration


def calculate_sha256(path: Path) -> str:

    digest = hashlib.sha256()

    with path.open("rb") as source:

        for block in iter(
            lambda: source.read(1024 * 1024),
            b""
        ):

            digest.update(block)

    return digest.hexdigest()


# =====================================================
# STREAM AUDIO AND WORD BOUNDARIES
# =====================================================

async def generate_stream(
    request: TTSRequest,
    temporary_audio: Path
):

    words = []
    audio_bytes = 0
    chunk_types = {}

    communicate = edge_tts.Communicate(
        text=request.narration,
        voice=request.voice,
        rate=request.rate,
        pitch=request.pitch,
        boundary="WordBoundary"
    )

    with temporary_audio.open("wb") as audio_file:

        async for chunk in communicate.stream():

            chunk_type = chunk["type"]

            chunk_types[chunk_type] = (
                chunk_types.get(chunk_type, 0) + 1
            )

            if chunk_type == "audio":

                data = chunk["data"]

                audio_file.write(data)

                audio_bytes += len(data)

            elif chunk_type == "WordBoundary":

                offset = chunk["offset"]
                duration = chunk["duration"]
                text = chunk["text"]

                if (
                    type(offset) is not int
                    or type(duration) is not int
                    or offset < 0
                    or duration <= 0
                    or not isinstance(text, str)
                    or not text.strip()
                ):

                    raise ValueError(
                        "Invalid word boundary received."
                    )

                end_ticks = offset + duration

                words.append({
                    "index": len(words),
                    "text": text,

                    "offsetTicks": offset,
                    "durationTicks": duration,

                    "startSeconds":
                        offset / TICKS_PER_SECOND,

                    "endSeconds":
                        end_ticks / TICKS_PER_SECOND,

                    "durationSeconds":
                        duration / TICKS_PER_SECOND
                })

    return {
        "words": words,
        "audioBytes": audio_bytes,
        "chunkTypes": chunk_types
    }


# =====================================================
# TIMESTAMP VALIDATION
# =====================================================

def validate_timing(
    words,
    audio_duration,
    audio_bytes
):

    first_start = (
        words[0]["startSeconds"]
        if words else None
    )

    last_end = max(
        (word["endSeconds"] for word in words),
        default=0
    )

    monotonic = all(
        words[i]["offsetTicks"]
        >= words[i - 1]["offsetTicks"]
        for i in range(1, len(words))
    )

    valid_values = all(
        math.isfinite(word["startSeconds"])
        and math.isfinite(word["endSeconds"])
        and word["startSeconds"] >= 0
        and word["durationSeconds"] > 0
        and word["endSeconds"] > word["startSeconds"]
        and bool(word["text"].strip())
        for word in words
    )

    checks = {

        "audioGenerated":
            audio_bytes > 0,

        "audioDurationValid":
            math.isfinite(audio_duration)
            and audio_duration > 0,

        "wordBoundariesReceived":
            len(words) > 0,

        "timestampsMonotonic":
            monotonic,

        "boundaryValuesValid":
            valid_values,

        "timestampsWithinAudio":
            last_end <= (
                audio_duration + MAX_BOUNDARY_OVERRUN
            ),

        "sequentialWordIndexes":
            all(
                word["index"] == index
                for index, word in enumerate(words)
            )
    }

    failed_checks = [
        name
        for name, passed in checks.items()
        if not passed
    ]

    return {
        "passed": not failed_checks,

        "totalChecks": len(checks),

        "passedChecks": sum(checks.values()),

        "failedChecks": failed_checks,

        "checks": checks,

        "firstWordStartSeconds": first_start,

        "lastWordEndSeconds": last_end,

        "remainingAudioSeconds":
            round(audio_duration - last_end, 7)
    }


# =====================================================
# SERVICE HEALTH
# =====================================================

@app.get("/health")
async def health():

    return {
        "status": "healthy",

        "service": "video-tts-service",

        "engine": "edge-tts",

        "apiVersion": API_VERSION,

        "edgeTtsVersion": version("edge-tts"),

        "wordBoundarySupported": True,

        "timingSchemaVersion":
            TIMING_SCHEMA_VERSION,

        "timingEnabled": True,

        "audioFingerprintEnabled": True,

        "maxConcurrentGenerations": 2,

        "activeRequests": len(active_requests)
    }


# =====================================================
# PRODUCTION ENDPOINT
# =====================================================

@app.post("/generate")
async def generate_audio(request: TTSRequest):

    if not request.narration.strip():

        raise HTTPException(
            status_code=422,
            detail="Narration cannot be empty."
        )

    request_key = (
        request.productionId,
        request.sceneId
    )

    if request_key in active_requests:

        raise HTTPException(
            status_code=409,
            detail="This scene is already being generated."
        )

    active_requests.add(request_key)

    started = time.perf_counter()

    temporary_audio = None
    temporary_timing = None

    try:

        audio_dir = (
            OUTPUT_ROOT
            / request.productionId
            / "audio"
        )

        audio_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        audio_path = (
            audio_dir / f"{request.sceneId}.mp3"
        )

        timing_path = (
            audio_dir
            / f"{request.sceneId}.timing.json"
        )

        unique_id = uuid4().hex

        temporary_audio = (
            audio_dir
            / f"{request.sceneId}-{unique_id}.tmp.mp3"
        )

        temporary_timing = (
            audio_dir
            / f"{request.sceneId}-{unique_id}.tmp.json"
        )

        async with tts_semaphore:

            stream_result = await asyncio.wait_for(
                generate_stream(
                    request,
                    temporary_audio
                ),
                timeout=180
            )

        if (
            not temporary_audio.is_file()
            or temporary_audio.stat().st_size <= 0
        ):

            raise RuntimeError(
                "Generated audio file is empty."
            )

        audio_size = temporary_audio.stat().st_size

        if audio_size != stream_result["audioBytes"]:

            raise RuntimeError(
                "Audio stream size mismatch."
            )

        audio_duration = await asyncio.to_thread(
            measure_audio_duration,
            temporary_audio
        )

        words = stream_result["words"]

        timing_validation = validate_timing(
            words,
            audio_duration,
            audio_size
        )

        if not timing_validation["passed"]:

            raise RuntimeError(
                "Timestamp validation failed: "
                + ", ".join(
                    timing_validation["failedChecks"]
                )
            )

        audio_sha256 = await asyncio.to_thread(
            calculate_sha256,
            temporary_audio
        )

        narration_sha256 = hashlib.sha256(
            request.narration.encode("utf-8")
        ).hexdigest()

        language = request.voice.split("-")[0]

        timing_document = {

            "schemaVersion":
                TIMING_SCHEMA_VERSION,

            "productionId":
                request.productionId,

            "sceneId":
                request.sceneId,

            "language": language,

            "engine": "edge-tts",

            "engineVersion":
                version("edge-tts"),

            "boundaryType": "WordBoundary",

            "ticksPerSecond":
                TICKS_PER_SECOND,

            "voice": request.voice,

            "rate": request.rate,

            "pitch": request.pitch,

            "narration": request.narration,

            "narrationSha256":
                narration_sha256,

            "audioFile": audio_path.name,

            "audioPath": str(audio_path),

            "relativeAudioPath": str(
                audio_path.relative_to(OUTPUT_ROOT)
            ),

            "audioSha256": audio_sha256,

            "audioSizeBytes": audio_size,

            "audioDurationSeconds":
                audio_duration,

            "wordBoundaryCount": len(words),

            "firstWordStartSeconds":
                timing_validation[
                    "firstWordStartSeconds"
                ],

            "lastWordEndSeconds":
                timing_validation[
                    "lastWordEndSeconds"
                ],

            "remainingAudioSeconds":
                timing_validation[
                    "remainingAudioSeconds"
                ],

            "chunkTypes":
                stream_result["chunkTypes"],

            "validation": timing_validation,

            "words": words
        }

        temporary_timing.write_text(
            json.dumps(
                timing_document,
                ensure_ascii=False,
                indent=2,
                allow_nan=False
            ),
            encoding="utf-8"
        )

        # Publish validated files.
        # Each replacement is atomic individually.
        # Consumers must verify the audio fingerprint.

        temporary_timing.replace(timing_path)

        temporary_audio.replace(audio_path)

        processing_seconds = round(
            time.perf_counter() - started,
            3
        )

        logger.info(
            "Generated %s/%s: %s words, %.3fs audio",
            request.productionId,
            request.sceneId,
            len(words),
            audio_duration
        )

        return {

            # Existing response fields

            "success": True,

            "productionId":
                request.productionId,

            "sceneId":
                request.sceneId,

            "voice": request.voice,

            "rate": request.rate,

            "pitch": request.pitch,

            "audioFile": audio_path.name,

            "audioPath": str(audio_path),

            "relativeAudioPath": str(
                audio_path.relative_to(OUTPUT_ROOT)
            ),

            "audioDurationSeconds":
                round(audio_duration, 3),

            "audioSizeBytes": audio_size,

            "audioStatus": "GENERATED",

            # New timing response fields

            "apiVersion": API_VERSION,

            "language": language,

            "audioSha256": audio_sha256,

            "narrationSha256":
                narration_sha256,

            "timingSchemaVersion":
                TIMING_SCHEMA_VERSION,

            "timingFile": timing_path.name,

            "timingPath": str(timing_path),

            "relativeTimingPath": str(
                timing_path.relative_to(OUTPUT_ROOT)
            ),

            "timingSizeBytes":
                timing_path.stat().st_size,

            "boundaryType": "WordBoundary",

            "wordBoundaryCount": len(words),

            "firstWordStartSeconds":
                timing_validation[
                    "firstWordStartSeconds"
                ],

            "lastWordEndSeconds":
                timing_validation[
                    "lastWordEndSeconds"
                ],

            "timingValidation":
                timing_validation,

            "timingStatus": "GENERATED",

            "readyForSubtitles": True,

            "processingSeconds":
                processing_seconds
        }

    except Exception:

        logger.exception(
            "Audio generation failed for %s/%s",
            request.productionId,
            request.sceneId
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "Audio or timing generation failed. "
                "Check service logs."
            )
        )

    finally:

        try:

            if temporary_audio is not None:

                temporary_audio.unlink(
                    missing_ok=True
                )

            if temporary_timing is not None:

                temporary_timing.unlink(
                    missing_ok=True
                )

        finally:

            active_requests.discard(request_key)
