# =====================================================
# PROFESSIONAL V2 - ASSEMBLY HTTP API
# =====================================================

import asyncio
import json
import logging
import shutil
import subprocess
import time

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from manifest_validator import (
    validate_manifest,
    ManifestValidationError,
    SUPPORTED_RESOLUTIONS,
    SUPPORTED_FPS,
    MAX_SCENES,
    MAX_DURATION_SECONDS,
)

from assembly_processor import (
    assemble_production,
    AssemblyError,
    ENCODING_PROFILES,
)

from media_verifier import (
    MediaVerificationError,
)


# =====================================================
# 1. SERVICE CONFIGURATION
# =====================================================

SERVICE_NAME = "video-assembly-service"
API_VERSION = "1.0.0"

OUTPUT_ROOT = Path("/output")

MAX_REQUEST_BYTES = 32 * 1024 * 1024

logger = logging.getLogger(SERVICE_NAME)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

assembly_lock = asyncio.Lock()

active_tasks = set()

service_state = {
    "ready": False,
    "ffmpegVersion": None,
    "ffprobeVersion": None,
    "startedAt": None,
    "activeProductionId": None,
    "activeStartedAt": None,
    "completedJobs": 0,
    "failedJobs": 0,
}


# =====================================================
# 2. STARTUP DEPENDENCY VERIFICATION
# =====================================================

def check_executable(name):

    executable = shutil.which(name)

    if executable is None:

        raise RuntimeError(
            f"Required executable missing: {name}"
        )

    result = subprocess.run(
        [executable, "-version"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    lines = result.stdout.splitlines()

    if not lines:

        raise RuntimeError(
            f"Unable to determine {name} version."
        )

    return lines[0]


def check_encoders():

    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    encoders = {
        parts[1]
        for line in result.stdout.splitlines()
        if len(parts := line.split()) >= 2
    }

    for required_encoder in (
        "libx264",
        "aac",
        "pcm_s16le",
    ):

        if required_encoder not in encoders:

            raise RuntimeError(
                "Required FFmpeg encoder missing: "
                + required_encoder
            )


@asynccontextmanager
async def lifespan(app):

    service_state["ffmpegVersion"] = (
        check_executable("ffmpeg")
    )

    service_state["ffprobeVersion"] = (
        check_executable("ffprobe")
    )

    check_encoders()

    if not OUTPUT_ROOT.is_dir():

        raise RuntimeError(
            "Shared /output directory is missing."
        )

    service_state["startedAt"] = (
        time.monotonic()
    )

    service_state["ready"] = True

    logger.info(
        "%s version %s is ready.",
        SERVICE_NAME,
        API_VERSION,
    )

    try:

        yield

    finally:

        service_state["ready"] = False

        if active_tasks:

            await asyncio.gather(
                *list(active_tasks),
                return_exceptions=True,
            )

        logger.info(
            "Assembly service stopped."
        )


app = FastAPI(
    title="Professional Video Assembly API",
    version=API_VERSION,
    lifespan=lifespan,
)


# =====================================================
# 3. STANDARD ERROR RESPONSE
# =====================================================

def error_response(
    status_code,
    error_code,
    message,
    production_id=None,
):

    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "service": SERVICE_NAME,
            "productionId": production_id,
            "errorCode": error_code,
            "message": str(message),
            "readyForUpload": False,
        },
    )


# =====================================================
# 4. REQUEST BODY VALIDATION
# =====================================================

def reject_json_constant(value):

    raise ValueError(
        f"Invalid JSON constant: {value}"
    )


async def read_json_body(request):

    content_type = (
        request.headers
        .get("content-type", "")
        .split(";")[0]
        .strip()
        .lower()
    )

    if content_type != "application/json":

        raise ManifestValidationError(
            "Content-Type must be application/json."
        )

    content_length = request.headers.get(
        "content-length"
    )

    if content_length is not None:

        try:

            declared_length = int(content_length)

        except ValueError as exc:

            raise ManifestValidationError(
                "Invalid Content-Length."
            ) from exc

        if (
            declared_length < 0
            or declared_length > MAX_REQUEST_BYTES
        ):

            raise ManifestValidationError(
                "Request body exceeds allowed size."
            )

    body = bytearray()

    async for chunk in request.stream():

        if len(body) + len(chunk) > MAX_REQUEST_BYTES:

            raise ManifestValidationError(
                "Request body exceeds allowed size."
            )

        body.extend(chunk)

    try:

        payload = json.loads(
            body,
            parse_constant=reject_json_constant,
        )

    except (
        json.JSONDecodeError,
        UnicodeDecodeError,
        ValueError,
        RecursionError,
    ) as exc:

        raise ManifestValidationError(
            "Invalid JSON request body."
        ) from exc

    if not isinstance(payload, dict):

        raise ManifestValidationError(
            "Request body must be a JSON object."
        )

    return payload


# =====================================================
# 5. HEALTH ENDPOINT
# =====================================================

@app.get("/health")
async def health():

    uptime = 0

    if service_state["startedAt"] is not None:

        uptime = round(
            time.monotonic()
            - service_state["startedAt"],
            3,
        )

    active_elapsed = None

    if service_state["activeStartedAt"] is not None:

        active_elapsed = round(
            time.monotonic()
            - service_state["activeStartedAt"],
            3,
        )

    result = {
        "status": (
            "healthy"
            if service_state["ready"]
            else "unavailable"
        ),

        "service": SERVICE_NAME,
        "engine": "ffmpeg",
        "apiVersion": API_VERSION,

        "ffmpegReady": bool(
            service_state["ffmpegVersion"]
        ),

        "ffprobeReady": bool(
            service_state["ffprobeVersion"]
        ),

        "ffmpegVersion":
            service_state["ffmpegVersion"],

        "ffprobeVersion":
            service_state["ffprobeVersion"],

        "outputDirectoryReady":
            OUTPUT_ROOT.is_dir(),

        "assembling": assembly_lock.locked(),

        "maxConcurrentAssemblies": 1,

        "activeProductionId":
            service_state["activeProductionId"],

        "activeElapsedSeconds": active_elapsed,

        "completedJobs":
            service_state["completedJobs"],

        "failedJobs":
            service_state["failedJobs"],

        "uptimeSeconds": uptime,
    }

    return JSONResponse(
        status_code=(
            200 if service_state["ready"] else 503
        ),
        content=result,
    )


# =====================================================
# 6. CAPABILITIES ENDPOINT
# =====================================================

@app.get("/capabilities")
async def capabilities():

    return {
        "success": True,
        "service": SERVICE_NAME,
        "apiVersion": API_VERSION,
        "schemaVersion": "2.0",

        "supportedResolutions": [
            {
                "width": width,
                "height": height,
            }
            for width, height
            in sorted(SUPPORTED_RESOLUTIONS)
        ],

        "supportedFps":
            sorted(SUPPORTED_FPS),

        "qualityProfiles":
            ENCODING_PROFILES,

        "supportedLanguages": [
            "ar",
            "en",
        ],

        "maxScenes": MAX_SCENES,

        "maxDurationSeconds":
            MAX_DURATION_SECONDS,

        "maxConcurrentAssemblies": 1,

        "maxRequestBytes":
            MAX_REQUEST_BYTES,

        "videoCodec": "h264",
        "audioCodec": "aac",
        "pixelFormat": "yuv420p",
        "colorRange": "tv",

        "audioSampleRate": 48000,
        "audioChannels": 2,

        "originalNarrationUsed": True,
        "exactPCMNormalization": True,
        "exactFrameCountRequired": True,
        "frameTimestampVerification": True,
        "fullDecodeVerification": True,
        "fastStartVerification": True,

        "existingOutputOverwrite": False,

        "executionMode": "synchronous",

        "subtitlesImplemented": False,
        "youtubeUploadImplemented": False,
    }


# =====================================================
# 7. MANIFEST VALIDATION ENDPOINT
# =====================================================

@app.post("/validate")
async def validate(request: Request):

    production_id = None

    try:

        payload = await read_json_body(
            request
        )

        production_id = payload.get(
            "productionId"
        )

        validated = await asyncio.to_thread(
            validate_manifest,
            payload,
        )

        return {
            "success": True,
            "productionId":
                validated["productionId"],

            "schemaVersion": "2.0",

            "totalScenes":
                validated["totalScenes"],

            "totalFrames":
                validated["totalFrames"],

            "durationSeconds":
                validated["durationSeconds"],

            "resolution":
                validated["resolution"],

            "manifestValidation":
                validated["manifestValidation"],

            "readyForAssembly": True,
            "readyForUpload": False,
        }

    except ManifestValidationError as exc:

        return error_response(
            400,
            "INVALID_MANIFEST",
            exc,
            production_id,
        )

    except Exception:

        logger.exception(
            "Unexpected manifest validation failure."
        )

        return error_response(
            500,
            "VALIDATION_FAILED",
            "Unexpected validation failure.",
            production_id,
        )


# =====================================================
# 8. ASSEMBLY EXECUTION
# =====================================================

async def execute_assembly(
    payload,
    production_id,
):

    try:

        result = await asyncio.to_thread(
            assemble_production,
            payload,
        )

        service_state["completedJobs"] += 1

        logger.info(
            "Assembly completed: %s",
            production_id,
        )

        return result

    except Exception:

        service_state["failedJobs"] += 1

        raise

    finally:

        service_state["activeProductionId"] = None

        service_state["activeStartedAt"] = None

        assembly_lock.release()


# =====================================================
# 9. ASSEMBLY ENDPOINT
# =====================================================

@app.post("/assemble")
async def assemble(request: Request):

    production_id = None

    if not service_state["ready"]:

        return error_response(
            503,
            "SERVICE_UNAVAILABLE",
            "Assembly service is not ready.",
        )

    try:

        payload = await read_json_body(
            request
        )

        validated = await asyncio.to_thread(
            validate_manifest,
            payload,
        )

        production_id = validated[
            "productionId"
        ]

    except ManifestValidationError as exc:

        return error_response(
            400,
            "INVALID_MANIFEST",
            exc,
            production_id,
        )

    except Exception:

        logger.exception(
            "Unexpected request validation failure."
        )

        return error_response(
            500,
            "VALIDATION_FAILED",
            "Unexpected request validation failure.",
        )

    if assembly_lock.locked():

        return error_response(
            429,
            "ASSEMBLY_BUSY",
            "Another production is being assembled.",
            production_id,
        )

    await assembly_lock.acquire()

    final_video = Path(
        validated["output"]["videoPath"]
    )

    final_manifest = Path(
        validated["output"]["manifestPath"]
    )

    if (
        final_video.exists()
        or final_manifest.exists()
    ):

        assembly_lock.release()

        return error_response(
            409,
            "OUTPUT_ALREADY_EXISTS",
            "Final production output already exists.",
            production_id,
        )

    service_state["activeProductionId"] = (
        production_id
    )

    service_state["activeStartedAt"] = (
        time.monotonic()
    )

    logger.info(
        "Starting assembly: %s",
        production_id,
    )

    task = asyncio.create_task(
        execute_assembly(
            payload,
            production_id,
        )
    )

    active_tasks.add(task)

    def cleanup_task(completed_task):

        active_tasks.discard(completed_task)

        if not completed_task.cancelled():

            completed_task.exception()

    task.add_done_callback(cleanup_task)

    try:

        result = await asyncio.shield(task)

        return JSONResponse(
            status_code=200,
            content=result,
        )

    except ManifestValidationError as exc:

        return error_response(
            400,
            "INVALID_MANIFEST",
            exc,
            production_id,
        )

    except MediaVerificationError as exc:

        logger.exception(
            "Final media verification failed."
        )

        return error_response(
            500,
            "MEDIA_VERIFICATION_FAILED",
            exc,
            production_id,
        )

    except AssemblyError as exc:

        logger.exception(
            "FFmpeg assembly failed."
        )

        return error_response(
            500,
            "ASSEMBLY_FAILED",
            exc,
            production_id,
        )

    except Exception:

        logger.exception(
            "Unexpected assembly failure."
        )

        return error_response(
            500,
            "INTERNAL_ERROR",
            "Unexpected assembly failure.",
            production_id,
        )