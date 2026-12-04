# =====================================================
# PROFESSIONAL V2 - ASSEMBLY MANIFEST VALIDATOR
# =====================================================

import math
import re

from pathlib import Path


OUTPUT_ROOT = Path("/output")

SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920),
}

SUPPORTED_FPS = {24, 25, 30, 60}

MAX_SCENES = 1000
MAX_DURATION_SECONDS = 3600

DURATION_TOLERANCE = 0.001


class ManifestValidationError(ValueError):
    pass


# =====================================================
# 1. GENERAL VALIDATION HELPERS
# =====================================================

def require(condition, message):

    if not condition:
        raise ManifestValidationError(message)


def is_integer(value):

    return type(value) is int


def is_number(value):

    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def is_text(value, max_length=20000):

    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= max_length
    )


def duration_matches(actual, expected):

    return (
        is_number(actual)
        and abs(actual - expected)
        <= DURATION_TOLERANCE
    )


# =====================================================
# 2. SECURE SOURCE FILE VALIDATION
# =====================================================

def validate_source_file(value, expected_path):

    require(
        isinstance(value, str),
        "Source file path must be a string."
    )

    require(
        value == str(expected_path),
        f"Unexpected source file path: {value}"
    )

    try:

        root = OUTPUT_ROOT.resolve(strict=True)

        expected_resolved = (
            root / expected_path.relative_to(OUTPUT_ROOT)
        )

        actual_resolved = Path(value).resolve(
            strict=True
        )

        require(
            actual_resolved == expected_resolved,
            f"Source path redirection detected: {value}"
        )

        require(
            actual_resolved.is_relative_to(root),
            f"Source path escapes output directory: {value}"
        )

        require(
            actual_resolved.is_file(),
            f"Source is not a regular file: {value}"
        )

        file_size = actual_resolved.stat().st_size

        require(
            file_size > 0,
            f"Source file is empty: {value}"
        )

        return file_size

    except OSError as exc:

        raise ManifestValidationError(
            f"Source file unavailable: {value}"
        ) from exc

    except RuntimeError as exc:

        raise ManifestValidationError(
            f"Invalid source path: {value}"
        ) from exc


# =====================================================
# 3. OUTPUT PATH VALIDATION
# =====================================================

def validate_output_paths(output, production_id):

    require(
        isinstance(output, dict),
        "Missing output configuration."
    )

    directory = (
        OUTPUT_ROOT / production_id / "final"
    )

    expected = {
        "directory": str(directory),

        "videoPath": str(
            directory / "final_video.mp4"
        ),

        "subtitlePath": str(
            directory / "subtitles.srt"
        ),

        "manifestPath": str(
            directory / "assembly_manifest.json"
        ),
    }

    root = OUTPUT_ROOT.resolve(strict=True)

    for key, expected_value in expected.items():

        actual_value = output.get(key)

        require(
            actual_value == expected_value,
            f"Invalid output path: {key}"
        )

        path = Path(expected_value)

        expected_resolved = (
            root / path.relative_to(OUTPUT_ROOT)
        )

        require(
            path.resolve(strict=False)
            == expected_resolved,
            f"Output path redirection detected: {key}"
        )

    return expected


# =====================================================
# 4. ENCODING CONFIGURATION
# =====================================================

def validate_encoding(encoding):

    require(
        isinstance(encoding, dict),
        "Missing encoding configuration."
    )

    expected = {

        "videoCodec": "h264",
        "audioCodec": "aac",

        "pixelFormat": "yuv420p",
        "colorRange": "tv",

        "audioSampleRate": 48000,
        "audioChannels": 2,

        "normalizeSceneDurations": True,
        "exactFrameCount": True,
        "fastStart": True,
    }

    for key, expected_value in expected.items():

        actual = encoding.get(key)

        require(
            type(actual) is type(expected_value)
            and actual == expected_value,
            f"Unsupported encoding setting: {key}"
        )

    return expected


# =====================================================
# 5. MAIN MANIFEST VALIDATION
# =====================================================

def validate_manifest(manifest):

    require(
        isinstance(manifest, dict),
        "Assembly manifest must be a JSON object."
    )

    require(
        manifest.get("schemaVersion") == "2.0",
        "Unsupported manifest schema version."
    )

    production_id = manifest.get("productionId")

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]{1,20}",
            production_id
        ) is not None,
        "Invalid production ID."
    )

    title = manifest.get("title")

    require(
        is_text(title, 500),
        "Invalid production title."
    )

    language = manifest.get("language")

    require(
        language in ("ar", "en"),
        "Unsupported production language."
    )

    quality = manifest.get("quality")

    require(
        quality in (
            "draft",
            "standard",
            "professional",
            "premium",
        ),
        "Unsupported production quality."
    )

    # -------------------------------------------------
    # 6. RESOLUTION AND FRAME RATE
    # -------------------------------------------------

    resolution = manifest.get("resolution")

    require(
        isinstance(resolution, dict),
        "Missing resolution configuration."
    )

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    require(
        is_integer(width)
        and is_integer(height)
        and (width, height)
        in SUPPORTED_RESOLUTIONS,
        "Unsupported output resolution."
    )

    require(
        is_integer(fps)
        and fps in SUPPORTED_FPS,
        "Unsupported output frame rate."
    )

    # -------------------------------------------------
    # 7. PRODUCTION TIMING
    # -------------------------------------------------

    total_scenes = manifest.get("totalScenes")
    total_frames = manifest.get("totalFrames")

    require(
        is_integer(total_scenes)
        and 1 <= total_scenes <= MAX_SCENES,
        "Invalid total scene count."
    )

    require(
        is_integer(total_frames)
        and 1 <= total_frames
        <= MAX_DURATION_SECONDS * fps,
        "Invalid total production frame count."
    )

    duration_seconds = total_frames / fps

    require(
        duration_matches(
            manifest.get("durationSeconds"),
            duration_seconds
        ),
        "Production duration does not match frame count."
    )

    scenes = manifest.get("scenes")

    require(
        isinstance(scenes, list)
        and len(scenes) == total_scenes,
        "Manifest scene count mismatch."
    )

    # -------------------------------------------------
    # 8. OUTPUT AND ENCODING SETTINGS
    # -------------------------------------------------

    output = validate_output_paths(
        manifest.get("output"),
        production_id
    )

    encoding = validate_encoding(
        manifest.get("encoding")
    )

    # -------------------------------------------------
    # 9. VALIDATE EVERY SCENE
    # -------------------------------------------------

    seen_scene_ids = set()
    seen_video_paths = set()

    expected_start_frame = 0

    total_video_bytes = 0
    total_audio_bytes = 0
    total_narration_seconds = 0.0

    validated_scenes = []

    for index, scene in enumerate(scenes):

        require(
            isinstance(scene, dict),
            f"Invalid scene object at index {index}."
        )

        scene_id = scene.get("sceneId")

        require(
            isinstance(scene_id, str)
            and re.fullmatch(
                r"S[0-9]{3,12}",
                scene_id
            ) is not None,
            f"Invalid scene ID at index {index}."
        )

        prefix = f"{production_id}:{scene_id}"

        require(
            scene_id not in seen_scene_ids,
            f"{prefix}: Duplicate scene ID."
        )

        seen_scene_ids.add(scene_id)

        scene_order = scene.get("sceneOrder")

        require(
            is_integer(scene_order)
            and scene_order == index + 1,
            f"{prefix}: Incorrect scene order."
        )

        require(
            scene.get("validationPassed") is True,
            f"{prefix}: Scene validation failed."
        )

        require(
            is_text(scene.get("title"), 500),
            f"{prefix}: Invalid scene title."
        )

        require(
            is_text(scene.get("narration")),
            f"{prefix}: Missing narration."
        )

        # ---------------------------------------------
        # Scene timing
        # ---------------------------------------------

        frames = scene.get("totalFrames")

        require(
            is_integer(frames)
            and 1 <= frames <= 36000,
            f"{prefix}: Invalid scene frame count."
        )

        start_frame = scene.get("startFrame")

        end_frame = scene.get(
            "endFrameExclusive"
        )

        require(
            is_integer(start_frame)
            and start_frame == expected_start_frame,
            f"{prefix}: Discontinuous scene timeline."
        )

        require(
            is_integer(end_frame)
            and end_frame == start_frame + frames,
            f"{prefix}: Invalid scene end frame."
        )

        scene_duration = frames / fps

        require(
            duration_matches(
                scene.get("durationSeconds"),
                scene_duration
            ),
            f"{prefix}: Scene duration mismatch."
        )

        require(
            duration_matches(
                scene.get("startSeconds"),
                start_frame / fps
            ),
            f"{prefix}: Incorrect start time."
        )

        require(
            duration_matches(
                scene.get("endSeconds"),
                end_frame / fps
            ),
            f"{prefix}: Incorrect end time."
        )

        # ---------------------------------------------
        # Narration timing
        # ---------------------------------------------

        narration_duration = scene.get(
            "audioDurationSeconds"
        )

        require(
            is_number(narration_duration)
            and 0 < narration_duration
            <= scene_duration + DURATION_TOLERANCE,
            f"{prefix}: Narration exceeds scene duration."
        )

        # ---------------------------------------------
        # Canonical source paths
        # ---------------------------------------------

        relative_video_path = (
            f"{production_id}/composed/{scene_id}.mp4"
        )

        expected_video_path = (
            OUTPUT_ROOT / relative_video_path
        )

        expected_audio_path = (
            OUTPUT_ROOT
            / production_id
            / "audio"
            / f"{scene_id}.mp3"
        )

        require(
            scene.get("relativeVideoPath")
            == relative_video_path,
            f"{prefix}: Incorrect relative video path."
        )

        require(
            str(expected_video_path)
            not in seen_video_paths,
            f"{prefix}: Duplicate video path."
        )

        seen_video_paths.add(
            str(expected_video_path)
        )

        video_bytes = validate_source_file(
            scene.get("videoPath"),
            expected_video_path
        )

        audio_bytes = validate_source_file(
            scene.get("audioPath"),
            expected_audio_path
        )

        require(
            is_integer(scene.get("sizeBytes"))
            and scene["sizeBytes"] == video_bytes,
            f"{prefix}: Video file size mismatch."
        )

        # ---------------------------------------------
        # Collect validated scene
        # ---------------------------------------------

        validated_scenes.append({

            **scene,

            "videoPath": str(
                expected_video_path
            ),

            "audioPath": str(
                expected_audio_path
            ),

            "videoSizeBytes": video_bytes,
            "audioSizeBytes": audio_bytes,

            "durationSeconds": scene_duration,

            "sourceFilesValidated": True,
        })

        expected_start_frame = end_frame

        total_video_bytes += video_bytes
        total_audio_bytes += audio_bytes

        total_narration_seconds += (
            narration_duration
        )

    # -------------------------------------------------
    # 10. FINAL PRODUCTION CONSISTENCY
    # -------------------------------------------------

    require(
        expected_start_frame == total_frames,
        "Combined scene frames do not match production."
    )

    require(
        len(seen_scene_ids) == total_scenes,
        "Missing or duplicated scenes."
    )

    # -------------------------------------------------
    # 11. RETURN VALIDATED MANIFEST
    # -------------------------------------------------

    return {

        **manifest,

        "resolution": {
            "width": width,
            "height": height,
            "fps": fps,
        },

        "totalFrames": total_frames,
        "durationSeconds": duration_seconds,

        "scenes": validated_scenes,

        "output": output,
        "encoding": encoding,

        "manifestValidation": {

            "passed": True,

            "productionIdentityValid": True,
            "allScenesValidated": True,
            "sourceFilesValidated": True,
            "sourcePathsValidated": True,
            "outputPathsValidated": True,
            "continuousTimeline": True,
            "encodingValidated": True,

            "totalScenes": total_scenes,
            "totalFrames": total_frames,

            "totalSourceVideoBytes":
                total_video_bytes,

            "totalSourceAudioBytes":
                total_audio_bytes,

            "totalNarrationSeconds":
                round(total_narration_seconds, 6),

            "failedChecks": [],
        },
    }