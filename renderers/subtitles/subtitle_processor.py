
import json
import math
import re
import os

from pathlib import Path
from time import perf_counter
from uuid import uuid4

from timing_validator import validate_timing
from text_alignment import align_text
from phrase_grouper import group_phrases
from global_synchronizer import (
    synchronize_production,
    write_global_subtitles,
)
from subtitle_verifier import (
    verify_production_subtitles,
)


OUTPUT_ROOT = Path("/output")

SUPPORTED_PROFILES = (
    "educational",
    "dynamic",
    "short-form",
)

SUPPORTED_RESOLUTIONS = (
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920),
)

SUPPORTED_FRAME_RATES = (
    24, 25, 30, 60
)

MAX_SCENES = 500
MAX_DURATION_SECONDS = 3600


class SubtitleProcessorError(ValueError):
    pass


def require(condition, message):

    if not condition:
        raise SubtitleProcessorError(message)


def finite_number(value):

    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


# =====================================================
# REQUEST VALIDATION
# =====================================================

def validate_request(request):

    require(
        isinstance(request, dict),
        "Invalid subtitle request."
    )

    manifest = request.get("assemblyManifest")
    settings = request.get("subtitleSettings")

    require(
        isinstance(manifest, dict),
        "Missing assembly manifest."
    )

    require(
        isinstance(settings, dict),
        "Missing subtitle settings."
    )

    require(
        manifest.get("schemaVersion") == "2.0",
        "Unsupported assembly manifest schema."
    )

    production_id = manifest.get("productionId")

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]+", production_id
        ),
        "Invalid production identity."
    )

    language = manifest.get("language")

    require(
        language in ("ar", "en"),
        "Unsupported subtitle language."
    )

    enabled = settings.get("enabled", True)

    require(
        type(enabled) is bool,
        "Invalid subtitle enabled setting."
    )

    profile = settings.get(
        "profile", "educational"
    )

    require(
        profile in SUPPORTED_PROFILES,
        "Unsupported subtitle profile."
    )

    export_srt = settings.get(
        "exportSrt", True
    )

    export_ass = settings.get(
        "exportAss", True
    )

    require(
        type(export_srt) is bool
        and type(export_ass) is bool,
        "Invalid subtitle export settings."
    )

    if enabled:

        require(
            export_srt and export_ass,
            "Version 1.0 requires both "
            "SRT and ASS exports."
        )

    resolution = manifest.get("resolution")

    require(
        isinstance(resolution, dict),
        "Missing production resolution."
    )

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    require(
        type(width) is int
        and type(height) is int
        and (width, height)
        in SUPPORTED_RESOLUTIONS,
        "Unsupported production resolution."
    )

    require(
        type(fps) is int
        and fps in SUPPORTED_FRAME_RATES,
        "Unsupported frame rate."
    )

    scenes = manifest.get("scenes")

    require(
        isinstance(scenes, list)
        and 1 <= len(scenes) <= MAX_SCENES,
        "Invalid production scene count."
    )

    require(
        manifest.get("totalScenes") == len(scenes),
        "Manifest scene count mismatch."
    )

    current_frame = 0
    seen = set()

    for order, scene in enumerate(scenes, 1):

        require(
            isinstance(scene, dict),
            "Invalid scene object."
        )

        scene_id = scene.get("sceneId")

        require(
            isinstance(scene_id, str)
            and re.fullmatch(
                r"S[0-9]{3,}", scene_id
            ),
            "Invalid scene identity."
        )

        require(
            scene_id not in seen,
            "Duplicate scene identity."
        )

        seen.add(scene_id)

        require(
            scene.get("sceneOrder") == order,
            "Invalid scene order."
        )

        frames = scene.get("totalFrames")

        require(
            type(frames) is int
            and frames > 0,
            "Invalid scene frame count."
        )

        require(
            type(scene.get("startFrame")) is int
            and type(
                scene.get("endFrameExclusive")
            ) is int
            and scene["startFrame"] == current_frame
            and scene["endFrameExclusive"]
            == current_frame + frames,
            "Discontinuous scene timeline."
        )

        audio_duration = scene.get(
            "audioDurationSeconds"
        )

        require(
            finite_number(audio_duration)
            and 0 < audio_duration <= frames / fps,
            "Invalid scene audio duration."
        )

        narration = scene.get("narration")

        require(
            isinstance(narration, str)
            and 1 <= len(narration.strip()) <= 20000,
            "Invalid scene narration."
        )

        expected_audio_path = (
            f"/output/{production_id}/audio/"
            f"{scene_id}.mp3"
        )

        require(
            scene.get("audioPath")
            == expected_audio_path,
            "Invalid scene audio path."
        )

        current_frame += frames

    require(
        type(manifest.get("totalFrames")) is int
        and manifest["totalFrames"]
        == current_frame,
        "Production frame count mismatch."
    )

    duration = current_frame / fps

    require(
        0 < duration <= MAX_DURATION_SECONDS,
        "Production duration exceeds limit."
    )

    declared_duration = manifest.get(
        "durationSeconds"
    )

    require(
        finite_number(declared_duration)
        and abs(declared_duration - duration)
        <= 0.001,
        "Production duration mismatch."
    )

    return {
        "productionId": production_id,
        "language": language,
        "enabled": enabled,
        "profile": profile,
        "exportSrt": export_srt,
        "exportAss": export_ass,
        "width": width,
        "height": height,
        "fps": fps,
        "totalScenes": len(scenes),
        "totalFrames": current_frame,
        "durationSeconds": duration,
    }


# =====================================================
# SOURCE FILE VALIDATION
# =====================================================

def validate_source_files(manifest):

    production_id = manifest["productionId"]

    root = OUTPUT_ROOT.resolve()

    production_root = (
        root / production_id
    )

    require(
        production_root.resolve()
        == production_root,
        "Unsafe production directory."
    )

    for scene in manifest["scenes"]:

        scene_id = scene["sceneId"]

        audio_directory = (
            production_root / "audio"
        )

        for filename in (
            f"{scene_id}.mp3",
            f"{scene_id}.timing.json"
        ):

            path = audio_directory / filename

            require(
                path.resolve() == path,
                f"Unsafe source path: {filename}"
            )

            require(
                path.is_file()
                and path.stat().st_size > 0,
                f"Missing source file: {filename}"
            )

    return True


# =====================================================
# REPORT FILE
# =====================================================

def write_report(path, report):

    temporary = path.with_name(
        f".{path.name}.{uuid4().hex}.tmp"
    )

    try:

        temporary.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                allow_nan=False
            ),
            encoding="utf-8"
        )

        os.replace(temporary, path)

    finally:

        temporary.unlink(missing_ok=True)


# =====================================================
# PUBLIC SUBTITLE PROCESSOR
# =====================================================

def process_subtitles(request):

    started = perf_counter()

    configuration = validate_request(request)

    manifest = request["assemblyManifest"]

    production_id = configuration[
        "productionId"
    ]

    language = configuration["language"]

    profile = configuration["profile"]

    if not configuration["enabled"]:

        return {
            "success": True,
            "productionId": production_id,
            "language": language,
            "subtitleStatus": "SKIPPED",
            "subtitleEnabled": False,
            "readyForQualityControl": True,
            "readyForUpload": False
        }

    validate_source_files(manifest)

    final_directory = (
        OUTPUT_ROOT
        / production_id
        / "final"
    )

    require(
        final_directory.is_dir()
        and final_directory.resolve()
        == final_directory,
        "Missing or unsafe final directory."
    )

    output_files = [
        final_directory / "subtitles.srt",
        final_directory / "subtitles.ass",
        final_directory
        / "subtitle_verification.json"
    ]

    require(
        not any(
            path.exists() or path.is_symlink()
            for path in output_files
        ),
        "Subtitle output already exists."
    )

    groupings = []
    scene_reports = []

    # -------------------------------------------------
    # PROCESS EACH SCENE
    # -------------------------------------------------

    for scene in manifest["scenes"]:

        scene_started = perf_counter()

        scene_id = scene["sceneId"]

        validated_timing = validate_timing(
            production_id,
            scene_id,
            expected_language=language,
            expected_narration=scene["narration"],
            expected_audio_duration=scene[
                "audioDurationSeconds"
            ]
        )

        alignment = align_text(
            validated_timing,
            strip_arabic_diacritics=(
                language == "ar"
            )
        )

        require(
            alignment.get(
                "readyForPhraseGrouping"
            ) is True,
            f"Alignment failed: {scene_id}"
        )

        grouping = group_phrases(
            alignment,
            profile_name=profile
        )

        require(
            grouping.get(
                "readyForSubtitleWriting"
            ) is True,
            f"Phrase grouping failed: {scene_id}"
        )

        require(
            grouping.get(
                "groupingValidation", {}
            ).get("passed") is True,
            f"Grouping validation failed: {scene_id}"
        )

        groupings.append(grouping)

        scene_reports.append({
            "sceneId": scene_id,
            "sceneOrder": scene["sceneOrder"],
            "cueCount": len(grouping["cues"]),
            "audioDurationSeconds": grouping[
                "audioDurationSeconds"
            ],
            "audioSha256": grouping[
                "audioSha256"
            ],
            "narrationSha256": grouping[
                "narrationSha256"
            ],
            "processingSeconds": round(
                perf_counter() - scene_started,
                3
            )
        })

    # -------------------------------------------------
    # VALIDATE GLOBAL TIMELINE BEFORE WRITING
    # -------------------------------------------------

    synchronize_production(
        manifest,
        groupings,
        profile_name=profile,
        output_root=OUTPUT_ROOT
    )

    # -------------------------------------------------
    # GENERATE AND INDEPENDENTLY VERIFY FILES
    # -------------------------------------------------

    try:

        generation = write_global_subtitles(
            manifest,
            groupings,
            profile_name=profile,
            output_root=OUTPUT_ROOT
        )

        verification = verify_production_subtitles(
            manifest,
            groupings,
            generation,
            profile_name=profile,
            output_root=OUTPUT_ROOT
        )

        require(
            verification.get(
                "subtitleVerification", {}
            ).get("passed") is True,
            "Independent subtitle verification failed."
        )

        result = {
            "success": True,
            "schemaVersion": "1.0",
            "service": "video-subtitle-service",
            "productionId": production_id,
            "language": language,
            "profileName": profile,
            "subtitleEnabled": True,
            "resolution": {
                "width": configuration["width"],
                "height": configuration["height"],
                "fps": configuration["fps"]
            },
            "totalScenes": configuration[
                "totalScenes"
            ],
            "totalFrames": configuration[
                "totalFrames"
            ],
            "durationSeconds": configuration[
                "durationSeconds"
            ],
            "cueCount": verification["cueCount"],
            "files": generation["files"],
            "sceneReports": scene_reports,
            "verification": verification,
            "processingSeconds": round(
                perf_counter() - started,
                3
            ),
            "subtitleStatus": "VERIFIED",
            "readyForQualityControl": True,
            "readyForUpload": False
        }

        report_path = (
            final_directory
            / "subtitle_verification.json"
        )

        result["verificationReportPath"] = str(
            report_path
        )

        write_report(report_path, result)

        return result

    except Exception:

        # This processor assumes exclusive access
        # to the production subtitle outputs.
        # Existing outputs were rejected above.

        for path in output_files:

            path.unlink(missing_ok=True)

        raise
