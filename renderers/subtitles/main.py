
import logging
import shutil

from threading import Lock

from fastapi import FastAPI, HTTPException

from subtitle_processor import (
    validate_request,
    validate_source_files,
    process_subtitles,
    SUPPORTED_PROFILES,
    SUPPORTED_RESOLUTIONS,
    SUPPORTED_FRAME_RATES,
    MAX_SCENES,
    MAX_DURATION_SECONDS,
)

from phrase_grouper import get_profile
from subtitle_writer import build_style


API_VERSION = "1.0.0"

logger = logging.getLogger(
    "video-subtitle-service"
)

app = FastAPI(
    title="AI Engineering Video Studio - Subtitles",
    version=API_VERSION
)

processing_lock = Lock()


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/health")
def health():

    ffprobe_available = (
        shutil.which("ffprobe") is not None
    )

    if not ffprobe_available:

        raise HTTPException(
            status_code=503,
            detail="FFprobe is unavailable."
        )

    return {
        "status": "healthy",
        "service": "video-subtitle-service",
        "apiVersion": API_VERSION,
        "engine": "python-subtitle-pipeline",
        "supportedLanguages": ["ar", "en"],
        "supportedFormats": ["srt", "ass"],
        "supportedProfiles": list(
            SUPPORTED_PROFILES
        ),
        "supportedFrameRates": list(
            SUPPORTED_FRAME_RATES
        ),
        "supportedResolutions": [
            {
                "width": width,
                "height": height
            }
            for width, height
            in SUPPORTED_RESOLUTIONS
        ],
        "ffprobeAvailable": ffprobe_available,
        "globalSynchronizationEnabled": True,
        "independentVerificationEnabled": True,
        "audioFingerprintVerification": True,
        "narrationFingerprintVerification": True,
        "maxConcurrentProductions": 1,
        "maxScenes": MAX_SCENES,
        "maxDurationSeconds": MAX_DURATION_SECONDS,
        "processing": processing_lock.locked()
    }


# =====================================================
# SUBTITLE PROFILES
# =====================================================

@app.get("/profiles")
def profiles():

    return {
        "success": True,
        "apiVersion": API_VERSION,
        "profiles": [
            {
                "name": name,
                "grouping": get_profile(name)
            }
            for name in SUPPORTED_PROFILES
        ],
        "supportedLanguages": ["ar", "en"],
        "supportedFormats": ["srt", "ass"],
        "arabicDisplayDiacritics": False,
        "defaultProfile": "educational"
    }


# =====================================================
# REQUEST VALIDATION
# =====================================================

@app.post("/validate")
def validate(request: dict):

    try:

        configuration = validate_request(
            request
        )

        source_files_verified = False

        if configuration["enabled"]:

            validate_source_files(
                request["assemblyManifest"]
            )

            source_files_verified = True

        return {
            "success": True,
            "service": "video-subtitle-service",
            "apiVersion": API_VERSION,
            "configuration": configuration,
            "requestValidationPassed": True,
            "sourceFilesVerified":
                source_files_verified,
            "deepTimingValidationPerformed": False,
            "readyForGeneration": True
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except Exception as error:

        logger.exception(
            "Subtitle request validation failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Subtitle validation failed."
        ) from error


# =====================================================
# PRODUCTION SUBTITLE GENERATION
# =====================================================

@app.post("/generate")
def generate(request: dict):

    if not processing_lock.acquire(
        blocking=False
    ):

        raise HTTPException(
            status_code=429,
            detail=(
                "Subtitle service is busy. "
                "Only one production is allowed "
                "at a time."
            )
        )

    try:

        result = process_subtitles(request)

        if result.get("success") is not True:

            raise RuntimeError(
                "Subtitle processor returned failure."
            )

        return result

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except FileExistsError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        ) from error

    except Exception as error:

        logger.exception(
            "Subtitle generation failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Subtitle processing failed."
        ) from error

    finally:

        processing_lock.release()
