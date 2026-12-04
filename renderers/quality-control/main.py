
import asyncio
import logging
import shutil
import time

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from quality_policy import get_supported_profiles, get_policy
from media_analyzer import analyze_media
from integrity_verifier import verify_production_integrity
from quality_processor import process_quality
from final_exporter import export_final


# =====================================================
# SERVICE CONFIGURATION
# =====================================================

SERVICE_NAME = "video-quality-control-service"
SERVICE_VERSION = "1.0.0"

OUTPUT_ROOT = Path("/output")

MAX_CONCURRENT_JOBS = 1

logger = logging.getLogger(SERVICE_NAME)

job_lock = asyncio.Lock()

service_state = {
    "ready": False,
    "activeOperation": None,
    "activeProductionId": None,
    "startedAt": None,
    "totalRequests": 0,
    "completedRequests": 0,
    "failedRequests": 0,
}


# =====================================================
# REQUEST MODELS
# =====================================================

class ProductionRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    productionId: str = Field(
        pattern=r"^video-[0-9]{1,40}$"
    )


class AnalysisRequest(ProductionRequest):

    quality: Literal[
        "draft",
        "standard",
        "professional",
        "premium"
    ] = "standard"


class IntegrityRequest(ProductionRequest):

    subtitleEnabled: StrictBool = True

    profileName: Literal[
        "educational",
        "dynamic",
        "short-form"
    ] = "educational"

    expectedVideoSha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$"
    )


class QualityRequest(IntegrityRequest):

    writeReport: StrictBool = True


class ExportRequest(ProductionRequest):

    exportMode: Literal[
        "clean",
        "burned",
        "both"
    ] = "both"

    subtitleEnabled: StrictBool = True

    profileName: Literal[
        "educational",
        "dynamic",
        "short-form"
    ] = "educational"

    testMode: StrictBool = False


# =====================================================
# STARTUP VALIDATION
# =====================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    required_tools = [
        "ffmpeg",
        "ffprobe",
        "fc-match"
    ]

    missing_tools = [
        tool for tool in required_tools
        if shutil.which(tool) is None
    ]

    if missing_tools:
        raise RuntimeError(
            f"Missing system tools: {missing_tools}"
        )

    if not OUTPUT_ROOT.is_dir():
        raise RuntimeError(
            "Shared output directory is unavailable."
        )

    service_state["ready"] = True
    service_state["startedAt"] = time.monotonic()

    logger.info(
        "%s version %s started",
        SERVICE_NAME,
        SERVICE_VERSION
    )

    try:
        yield

    finally:
        service_state["ready"] = False


app = FastAPI(
    title="AI Engineering Video Studio - Quality Control",
    version=SERVICE_VERSION,
    lifespan=lifespan
)


# =====================================================
# PATH VALIDATION
# =====================================================

def resolve_production_video(production_id):

    root = OUTPUT_ROOT.resolve()

    expected_path = (
        root
        / production_id
        / "final"
        / "final_video.mp4"
    )

    resolved_path = expected_path.resolve()

    if not resolved_path.is_relative_to(root):
        raise HTTPException(
            status_code=400,
            detail="Unsafe production path."
        )

    if resolved_path != expected_path:
        raise HTTPException(
            status_code=400,
            detail="Noncanonical production path."
        )

    if not resolved_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Production video does not exist."
        )

    if resolved_path.stat().st_size <= 0:
        raise HTTPException(
            status_code=422,
            detail="Production video is empty."
        )

    return resolved_path


# =====================================================
# EXCLUSIVE JOB EXECUTION
# =====================================================

async def execute_job(
    operation,
    production_id,
    function,
    /,
    **kwargs
):

    if not service_state["ready"]:
        raise HTTPException(
            status_code=503,
            detail="Quality control service is not ready."
        )

    if job_lock.locked():
        raise HTTPException(
            status_code=409,
            detail="Quality control service is busy.",
            headers={"Retry-After": "10"}
        )

    async with job_lock:

        service_state["activeOperation"] = operation
        service_state["activeProductionId"] = production_id
        service_state["totalRequests"] += 1

        started = time.monotonic()

        try:

            result = await run_in_threadpool(
                function,
                **kwargs
            )

            if not isinstance(result, dict):
                raise RuntimeError(
                    "Unexpected module response."
                )

            if result.get("success") is not True:
                raise RuntimeError(
                    "Module did not report successful execution."
                )

            service_state["completedRequests"] += 1

            return {
                **result,
                "service": SERVICE_NAME,
                "serviceVersion": SERVICE_VERSION,
                "operation": operation,
                "apiProcessingSeconds": round(
                    time.monotonic() - started,
                    3
                )
            }

        except Exception as exc:

            service_state["failedRequests"] += 1

            logger.exception(
                "Operation %s failed for %s",
                operation,
                production_id
            )

            raise HTTPException(
                status_code=500,
                detail={
                    "success": False,
                    "service": SERVICE_NAME,
                    "operation": operation,
                    "productionId": production_id,
                    "errorType": type(exc).__name__,
                    "message": str(exc),
                    "readyForUpload": False
                }
            ) from exc

        finally:

            service_state["activeOperation"] = None
            service_state["activeProductionId"] = None


# =====================================================
# HEALTH ENDPOINT
# =====================================================

@app.get("/health")
async def health():

    if not service_state["ready"]:
        raise HTTPException(
            status_code=503,
            detail="Service is not ready."
        )

    started_at = service_state["startedAt"]

    return {
        "status": "healthy",
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "ready": True,
        "busy": job_lock.locked(),
        "activeOperation":
            service_state["activeOperation"],
        "activeProductionId":
            service_state["activeProductionId"],
        "maxConcurrentJobs":
            MAX_CONCURRENT_JOBS,
        "outputDirectoryAvailable":
            OUTPUT_ROOT.is_dir(),
        "uptimeSeconds": round(
            time.monotonic() - started_at,
            3
        ),
        "statistics": {
            "totalRequests":
                service_state["totalRequests"],
            "completedRequests":
                service_state["completedRequests"],
            "failedRequests":
                service_state["failedRequests"]
        },
        "automaticPublicationEnabled": False
    }


# =====================================================
# QUALITY PROFILES
# =====================================================

@app.get("/profiles")
async def profiles():

    supported = get_supported_profiles()

    return {
        "success": True,
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "supportedProfiles": supported,
        "policies": {
            name: get_policy(name)
            for name in [
                "draft",
                "standard",
                "professional",
                "premium"
            ]
        },
        "supportedExportModes": [
            "clean",
            "burned",
            "both"
        ],
        "supportedSubtitleProfiles": [
            "educational",
            "dynamic",
            "short-form"
        ]
    }


# =====================================================
# MEDIA ANALYSIS
# =====================================================

@app.post("/analyze")
async def analyze(request: AnalysisRequest):

    video_path = resolve_production_video(
        request.productionId
    )

    return await execute_job(
        "ANALYZE_MEDIA",
        request.productionId,
        analyze_media,
        video_path=str(video_path),
        quality=request.quality
    )


# =====================================================
# INTEGRITY VERIFICATION
# =====================================================

@app.post("/verify")
async def verify(request: IntegrityRequest):

    resolve_production_video(
        request.productionId
    )

    return await execute_job(
        "VERIFY_INTEGRITY",
        request.productionId,
        verify_production_integrity,
        production_id=request.productionId,
        subtitle_enabled=request.subtitleEnabled,
        profile_name=request.profileName,
        expected_video_sha256=
            request.expectedVideoSha256
    )


# =====================================================
# QUALITY PROCESSING
# =====================================================

@app.post("/process")
async def process(request: QualityRequest):

    resolve_production_video(
        request.productionId
    )

    return await execute_job(
        "PROCESS_QUALITY",
        request.productionId,
        process_quality,
        production_id=request.productionId,
        subtitle_enabled=request.subtitleEnabled,
        profile_name=request.profileName,
        expected_video_sha256=
            request.expectedVideoSha256,
        write_report=request.writeReport
    )


# =====================================================
# FINAL EXPORT
# =====================================================

@app.post("/export")
async def export(request: ExportRequest):

    if (
        not request.subtitleEnabled
        and request.exportMode in ("burned", "both")
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Burned export requires enabled subtitles."
            )
        )

    resolve_production_video(
        request.productionId
    )

    return await execute_job(
        "EXPORT_FINAL",
        request.productionId,
        export_final,
        production_id=request.productionId,
        export_mode=request.exportMode,
        subtitle_enabled=request.subtitleEnabled,
        profile_name=request.profileName,
        test_mode=request.testMode
    )
