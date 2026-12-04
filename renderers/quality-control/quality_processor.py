
import json
import re
import time
import math
import os
import uuid

from pathlib import Path

from integrity_verifier import (
    verify_production_integrity,
    sha256_file,
    safe_file,
)

from media_analyzer import analyze_media


OUTPUT_ROOT = Path("/output")
SCHEMA_VERSION = "1.0"

SUPPORTED_PROFILES = (
    "educational",
    "dynamic",
    "short-form",
)


class QualityProcessingError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise QualityProcessingError(message)


def finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def atomic_write_json(path, document):

    path = Path(path)

    temporary = path.with_name(
        f".{path.name}.{uuid.uuid4().hex}.tmp"
    )

    try:

        with temporary.open(
            "x",
            encoding="utf-8"
        ) as file:

            json.dump(
                document,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary, path)

    finally:

        if temporary.exists():
            temporary.unlink()


def validate_request(
    production_id,
    subtitle_enabled,
    profile_name,
    expected_video_sha256,
):

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]{1,40}",
            production_id
        ),
        "Invalid production identity."
    )

    require(
        type(subtitle_enabled) is bool,
        "Subtitle configuration must be boolean."
    )

    require(
        profile_name in SUPPORTED_PROFILES,
        "Unsupported subtitle profile."
    )

    if expected_video_sha256 is not None:

        require(
            isinstance(expected_video_sha256, str)
            and re.fullmatch(
                r"[a-fA-F0-9]{64}",
                expected_video_sha256
            ),
            "Invalid expected video fingerprint."
        )


def verify_analysis_consistency(
    integrity,
    analysis,
):

    require(
        analysis.get("success") is True,
        "Media analysis failed."
    )

    require(
        analysis.get("mediaAnalysisStatus")
        == "COMPLETED",
        "Media analysis incomplete."
    )

    require(
        analysis.get("quality")
        == integrity["quality"],
        "Quality profile mismatch."
    )

    media = analysis["media"]

    require(
        media["path"]
        == integrity["files"]["video"]["path"],
        "Analyzed video path mismatch."
    )

    require(
        media["sizeBytes"]
        == integrity["files"]["video"]["sizeBytes"],
        "Analyzed video size mismatch."
    )

    for key in (
        "width",
        "height",
        "totalFrames",
    ):

        require(
            media[key] == integrity[key],
            f"Media metadata mismatch: {key}"
        )

    require(
        finite_number(media["fps"])
        and abs(
            media["fps"] - integrity["fps"]
        ) <= 0.000001,
        "Media frame rate mismatch."
    )

    require(
        abs(
            media["videoDurationSeconds"]
            - integrity["durationSeconds"]
        ) <= 0.001,
        "Media duration mismatch."
    )

    require(
        analysis["decodeVerification"][
            "fullDecodeVerified"
        ] is True,
        "Media decoding verification failed."
    )

    return {
        "passed": True,
        "productionConfigurationVerified": True,
        "mediaIdentityVerified": True,
        "resolutionVerified": True,
        "frameCountVerified": True,
        "frameRateVerified": True,
        "durationVerified": True,
        "decodeVerified": True,
    }


def make_quality_decision(analysis):

    summary = analysis["analysisSummary"]

    findings = analysis["findings"]

    require(
        isinstance(findings, list)
        and len(findings) > 0,
        "Missing quality findings."
    )

    require(
        summary["totalFindings"] == len(findings),
        "Quality finding count mismatch."
    )

    counters = (
        "passedFindings",
        "warnings",
        "normalizationFindings",
        "criticalFailures",
    )

    for key in counters:

        require(
            type(summary[key]) is int
            and summary[key] >= 0,
            f"Invalid quality counter: {key}"
        )

    require(
        sum(summary[key] for key in counters)
        == len(findings),
        "Quality finding totals mismatch."
    )

    critical = summary["criticalFailures"]
    warnings = summary["warnings"]
    normalization = summary["normalizationFindings"]

    if critical > 0:

        status = "FAILED"
        action = "STOP_PRODUCTION"

    elif warnings > 0:

        status = "REVIEW_REQUIRED"
        action = "MANUAL_REVIEW"

    elif normalization > 0:

        status = "NORMALIZATION_REQUIRED"
        action = "NORMALIZE_AUDIO"

    else:

        status = "PASS"
        action = "FINAL_EXPORT"

    return {
        "qualityControlStatus": status,
        "nextAction": action,
        "totalFindings": len(findings),
        "passedFindings": summary["passedFindings"],
        "warnings": warnings,
        "normalizationFindings": normalization,
        "criticalFailures": critical,
        "requiresReview": status == "REVIEW_REQUIRED",
        "normalizationRequired": normalization > 0,
        "readyForNormalization":
            status == "NORMALIZATION_REQUIRED",
        "readyForFinalExport":
            status == "PASS",
        "readyForUpload": False,
    }


def process_quality(
    production_id,
    subtitle_enabled=True,
    profile_name="educational",
    expected_video_sha256=None,
    write_report=True,
):

    started = time.perf_counter()

    validate_request(
        production_id,
        subtitle_enabled,
        profile_name,
        expected_video_sha256,
    )

    require(
        type(write_report) is bool,
        "write_report must be boolean."
    )

    final_directory = (
        OUTPUT_ROOT
        / production_id
        / "final"
    )

    report_path = (
        final_directory
        / "quality_control_report.json"
    )

    if write_report:

        require(
            not report_path.exists()
            and not report_path.is_symlink(),
            "Quality control report already exists."
        )

    # 1. Independent integrity verification

    integrity = verify_production_integrity(
        production_id,
        subtitle_enabled=subtitle_enabled,
        profile_name=profile_name,
        expected_video_sha256=expected_video_sha256,
    )

    require(
        integrity.get("success") is True
        and integrity["integrityVerification"][
            "passed"
        ] is True,
        "Production integrity verification failed."
    )

    video_metadata = integrity["files"]["video"]

    video_path = safe_file(
        video_metadata["path"]
    )

    # 2. Independent media quality analysis

    analysis = analyze_media(
        str(video_path),
        integrity["quality"],
    )

    # 3. Cross-check independent results

    consistency = verify_analysis_consistency(
        integrity,
        analysis,
    )

    # 4. Verify production files remain unchanged

    protected_files = [
        integrity["files"]["video"],
        integrity["files"]["manifest"],
    ]

    protected_files.extend(
        integrity["files"]["subtitles"].values()
    )

    for metadata in protected_files:

        path = safe_file(metadata["path"])

        require(
            path.stat().st_size
            == metadata["sizeBytes"],
            f"Production file size changed: {path.name}"
        )

        require(
            sha256_file(path)
            == metadata["sha256"],
            f"Production fingerprint changed: {path.name}"
        )

    for scene in integrity["sceneReports"]:

        audio_path = safe_file(
            OUTPUT_ROOT
            / production_id
            / "audio"
            / f"{scene['sceneId']}.mp3"
        )

        require(
            sha256_file(audio_path)
            == scene["audioSha256"],
            f"Narration changed: {scene['sceneId']}"
        )

    consistency["protectedFilesUnchanged"] = True
    consistency["narrationFilesUnchanged"] = True

    # 5. Determine the next production action

    decision = make_quality_decision(analysis)

    loudness = analysis["loudness"]

    normalization_plan = None

    if decision["readyForNormalization"]:

        classification = loudness["classification"]

        require(
            loudness.get("measurementValid") is True,
            "Invalid loudness measurements."
        )

        normalization_plan = {
            "required": True,
            "engine": "ffmpeg-loudnorm",
            "strategy": "two-pass",
            "preserveVideoStream": True,
            "preserveOriginalVideo": True,
            "preserveSubtitleTiming": True,
            "sourceVideoPath": str(video_path),
            "sourceVideoSha256":
                video_metadata["sha256"],
            "targetIntegratedLufs":
                classification["targetIntegratedLufs"],
            "maximumTruePeakDbtp":
                classification["maximumTruePeakDbtp"],
            "integratedToleranceLu":
                classification["integratedToleranceLu"],
            "targetLoudnessRangeLu": 11.0,
            "measurements": {
                "integratedLufs":
                    loudness["inputIntegratedLufs"],
                "truePeakDbtp":
                    loudness["inputTruePeakDbtp"],
                "loudnessRangeLu":
                    loudness["inputLoudnessRangeLu"],
                "thresholdLufs":
                    loudness["inputThresholdLufs"],
                "targetOffset":
                    loudness["targetOffset"],
            },
            "outputAudio": {
                "codec": "aac",
                "sampleRate": 48000,
                "channels": 2,
                "bitrate": "192k",
            },
            "postNormalizationVerificationRequired": True,
        }

        for value in (
            normalization_plan["measurements"].values()
        ):

            require(
                finite_number(value),
                "Non-finite normalization measurement."
            )

    # 6. Consolidated production report

    result = {
        "success": True,
        "schemaVersion": SCHEMA_VERSION,
        "engine": "production-quality-processor",
        "productionId": production_id,
        "language": integrity["language"],
        "quality": integrity["quality"],
        "subtitleEnabled": subtitle_enabled,
        "profileName": profile_name,
        "resolution": {
            "width": integrity["width"],
            "height": integrity["height"],
            "fps": integrity["fps"],
        },
        "totalScenes": integrity["totalScenes"],
        "totalFrames": integrity["totalFrames"],
        "durationSeconds":
            integrity["durationSeconds"],
        "files": integrity["files"],
        "integrityVerification": integrity,
        "mediaAnalysis": analysis,
        "consistencyVerification": consistency,
        "qualityDecision": decision,
        "normalizationPlan": normalization_plan,
        "warnings": integrity["warnings"],
        "qualityControlStatus":
            decision["qualityControlStatus"],
        "nextAction": decision["nextAction"],
        "readyForNormalization":
            decision["readyForNormalization"],
        "readyForFinalExport":
            decision["readyForFinalExport"],
        "readyForUpload": False,
        "processingSeconds": round(
            time.perf_counter() - started,
            3
        ),
        "qualityReportPath":
            str(report_path) if write_report else None,
    }

    if write_report:

        atomic_write_json(
            report_path,
            result
        )

    return result
