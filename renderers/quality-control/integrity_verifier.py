
import json
import re
import math
import hashlib
import time

from pathlib import Path

from media_verifier import verify_final_video
from timing_validator import validate_timing
from text_alignment import align_text
from phrase_grouper import group_phrases
from subtitle_verifier import verify_production_subtitles


OUTPUT_ROOT = Path("/output")
SCHEMA_VERSION = "1.0"

SUPPORTED_PROFILES = (
    "educational",
    "dynamic",
    "short-form",
)

SUPPORTED_QUALITIES = (
    "draft",
    "standard",
    "professional",
    "premium",
)

SUPPORTED_RESOLUTIONS = (
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920),
)

SUPPORTED_FPS = (24, 25, 30, 60)


class IntegrityVerificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise IntegrityVerificationError(message)


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def sha256_text(text):
    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def reject_constant(value):
    raise IntegrityVerificationError(
        f"Invalid JSON constant: {value}"
    )


def reject_duplicate_keys(pairs):
    result = {}

    for key, value in pairs:
        require(
            key not in result,
            f"Duplicate JSON key: {key}"
        )
        result[key] = value

    return result


def safe_file(path, maximum_size=None):
    path = Path(path)

    require(
        path.is_absolute(),
        f"Non-absolute path: {path}"
    )

    require(
        path.is_relative_to(OUTPUT_ROOT),
        f"Path outside output directory: {path}"
    )

    require(
        path.resolve() == path,
        f"Unsafe resolved path: {path}"
    )

    require(
        path.is_file() and not path.is_symlink(),
        f"Missing or unsafe file: {path}"
    )

    size = path.stat().st_size

    require(
        size > 0,
        f"Empty file: {path}"
    )

    if maximum_size is not None:
        require(
            size <= maximum_size,
            f"File exceeds size limit: {path}"
        )

    return path


def read_json(path):
    path = safe_file(
        path,
        maximum_size=32 * 1024 * 1024
    )

    result = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=reject_constant,
        object_pairs_hook=reject_duplicate_keys,
    )

    require(
        isinstance(result, dict),
        f"Expected JSON object: {path}"
    )

    return result


def finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def close_number(actual, expected, tolerance=0.000001):
    return (
        finite_number(actual)
        and finite_number(expected)
        and abs(actual - expected) <= tolerance
    )


def file_metadata(path):
    path = safe_file(path)

    return {
        "path": str(path),
        "filename": path.name,
        "sizeBytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def validate_manifest(manifest, production_id):

    require(
        manifest.get("schemaVersion") == "2.0",
        "Unsupported assembly manifest schema."
    )

    require(
        manifest.get("productionId") == production_id,
        "Assembly production identity mismatch."
    )

    language = manifest.get("language")
    quality = manifest.get("quality")

    require(
        language in ("ar", "en"),
        "Unsupported production language."
    )

    require(
        quality in SUPPORTED_QUALITIES,
        "Unsupported production quality."
    )

    resolution = manifest.get("resolution", {})

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    require(
        all(type(v) is int for v in (width, height, fps)),
        "Invalid resolution or frame rate type."
    )

    require(
        (width, height) in SUPPORTED_RESOLUTIONS,
        "Unsupported resolution."
    )

    require(
        fps in SUPPORTED_FPS,
        "Unsupported frame rate."
    )

    scenes = manifest.get("scenes")
    total_frames = manifest.get("totalFrames")

    require(
        isinstance(scenes, list)
        and 1 <= len(scenes) <= 500,
        "Invalid production scene count."
    )

    require(
        type(manifest.get("totalScenes")) is int
        and manifest["totalScenes"] == len(scenes),
        "Scene count mismatch."
    )

    require(
        type(total_frames) is int
        and 0 < total_frames <= fps * 3600,
        "Invalid production frame count."
    )

    duration = total_frames / fps

    require(
        close_number(
            manifest.get("durationSeconds"),
            duration
        ),
        "Production duration mismatch."
    )

    expected_start = 0
    seen_ids = set()

    for order, scene in enumerate(scenes, start=1):

        require(
            isinstance(scene, dict),
            "Invalid scene object."
        )

        scene_id = scene.get("sceneId")

        require(
            isinstance(scene_id, str)
            and re.fullmatch(r"S[0-9]{3,}", scene_id),
            "Invalid scene identity."
        )

        require(
            scene_id not in seen_ids,
            f"Duplicate scene: {scene_id}"
        )

        seen_ids.add(scene_id)

        require(
            type(scene.get("sceneOrder")) is int
            and scene["sceneOrder"] == order,
            f"Incorrect scene order: {scene_id}"
        )

        frames = scene.get("totalFrames")
        start = scene.get("startFrame")
        end = scene.get("endFrameExclusive")

        require(
            all(type(v) is int for v in (frames, start, end)),
            f"Invalid scene frame types: {scene_id}"
        )

        require(
            frames > 0
            and start == expected_start
            and end == start + frames,
            f"Discontinuous scene timeline: {scene_id}"
        )

        require(
            close_number(
                scene.get("startSeconds"),
                start / fps
            ),
            f"Scene start time mismatch: {scene_id}"
        )

        require(
            close_number(
                scene.get("endSeconds"),
                end / fps
            ),
            f"Scene end time mismatch: {scene_id}"
        )

        require(
            close_number(
                scene.get("durationSeconds"),
                frames / fps
            ),
            f"Scene duration mismatch: {scene_id}"
        )

        narration = scene.get("narration")
        audio_duration = scene.get("audioDurationSeconds")

        require(
            isinstance(narration, str)
            and narration.strip(),
            f"Missing narration: {scene_id}"
        )

        require(
            finite_number(audio_duration)
            and 0 < audio_duration <= frames / fps + 0.001,
            f"Invalid narration duration: {scene_id}"
        )

        expected_audio = (
            OUTPUT_ROOT
            / production_id
            / "audio"
            / f"{scene_id}.mp3"
        )

        expected_video = (
            OUTPUT_ROOT
            / production_id
            / "composed"
            / f"{scene_id}.mp4"
        )

        require(
            scene.get("audioPath") == str(expected_audio),
            f"Incorrect narration path: {scene_id}"
        )

        require(
            scene.get("videoPath") == str(expected_video),
            f"Incorrect scene video path: {scene_id}"
        )

        require(
            scene.get("validationPassed") is True,
            f"Scene validation not passed: {scene_id}"
        )

        safe_file(expected_audio)
        safe_file(expected_video)

        require(
            scene.get("sizeBytes")
            == expected_video.stat().st_size,
            f"Scene video size mismatch: {scene_id}"
        )

        expected_start = end

    require(
        expected_start == total_frames,
        "Final timeline frame count mismatch."
    )

    final_directory = (
        OUTPUT_ROOT / production_id / "final"
    )

    output = manifest.get("output", {})

    expected_paths = {
        "directory": final_directory,
        "videoPath": final_directory / "final_video.mp4",
        "subtitlePath": final_directory / "subtitles.srt",
        "manifestPath": final_directory / "assembly_manifest.json",
    }

    for key, path in expected_paths.items():
        require(
            output.get(key) == str(path),
            f"Invalid manifest output path: {key}"
        )

    return {
        "productionId": production_id,
        "language": language,
        "quality": quality,
        "width": width,
        "height": height,
        "fps": fps,
        "totalScenes": len(scenes),
        "totalFrames": total_frames,
        "durationSeconds": duration,
        "timelineVerified": True,
    }


def verify_production_integrity(
    production_id,
    subtitle_enabled=True,
    profile_name="educational",
    expected_video_sha256=None,
):

    started = time.perf_counter()

    require(
        isinstance(production_id, str)
        and re.fullmatch(r"video-[0-9]{1,40}", production_id),
        "Invalid production identity."
    )

    require(
        type(subtitle_enabled) is bool,
        "subtitle_enabled must be a boolean."
    )

    require(
        profile_name in SUPPORTED_PROFILES,
        "Unsupported subtitle profile."
    )

    final_directory = (
        OUTPUT_ROOT / production_id / "final"
    )

    manifest_path = (
        final_directory / "assembly_manifest.json"
    )

    video_path = final_directory / "final_video.mp4"

    assembly_document = read_json(manifest_path)

    manifest = assembly_document.get("assemblyManifest")

    require(
        isinstance(manifest, dict),
        "Missing assembly manifest."
    )

    configuration = validate_manifest(
        manifest,
        production_id
    )

    language = configuration["language"]

    # -------------------------------------------------
    # 1. INDEPENDENT FINAL VIDEO VERIFICATION
    # -------------------------------------------------

    video_before = file_metadata(video_path)

    media_verification = verify_final_video(
        video_path,
        manifest
    )

    require(
        media_verification.get("passed") is True,
        "Independent media verification failed."
    )

    require(
        media_verification.get("ffprobeVerified") is True,
        "FFprobe verification failed."
    )

    require(
        media_verification.get("totalChecks")
        == media_verification.get("passedChecks")
        and not media_verification.get("failedChecks"),
        "Incomplete media verification."
    )

    # -------------------------------------------------
    # 2. VIDEO FINGERPRINT
    # -------------------------------------------------

    if expected_video_sha256 is not None:

        require(
            isinstance(expected_video_sha256, str)
            and re.fullmatch(
                r"[a-fA-F0-9]{64}",
                expected_video_sha256
            ),
            "Invalid expected video fingerprint."
        )

        require(
            video_before["sha256"]
            == expected_video_sha256.lower(),
            "Final video fingerprint mismatch."
        )

        historical_fingerprint_verified = True

    else:
        historical_fingerprint_verified = False

    # -------------------------------------------------
    # 3. VERIFY NARRATION AND WORD TIMESTAMPS
    # -------------------------------------------------

    groupings = []
    scene_reports = []

    for scene in manifest["scenes"]:

        scene_id = scene["sceneId"]

        timing_path = (
            OUTPUT_ROOT
            / production_id
            / "audio"
            / f"{scene_id}.timing.json"
        )

        timing_document = read_json(timing_path)

        validated_timing = validate_timing(
            production_id,
            scene_id,
            expected_language=language,
            expected_narration=scene["narration"],
            expected_audio_duration=scene[
                "audioDurationSeconds"
            ],
        )

        audio_metadata = file_metadata(
            scene["audioPath"]
        )

        narration_hash = sha256_text(
            scene["narration"]
        )

        require(
            audio_metadata["sha256"]
            == timing_document.get("audioSha256"),
            f"Narration audio fingerprint mismatch: {scene_id}"
        )

        require(
            narration_hash
            == timing_document.get("narrationSha256"),
            f"Narration text fingerprint mismatch: {scene_id}"
        )

        report = {
            "sceneId": scene_id,
            "sceneOrder": scene["sceneOrder"],
            "audioDurationSeconds": scene[
                "audioDurationSeconds"
            ],
            "audioSha256": audio_metadata["sha256"],
            "narrationSha256": narration_hash,
            "wordBoundaryCount": timing_document[
                "wordBoundaryCount"
            ],
            "audioFingerprintVerified": True,
            "narrationFingerprintVerified": True,
            "wordTimingVerified": True,
        }

        if subtitle_enabled:

            alignment = align_text(
                validated_timing,
                strip_arabic_diacritics=(
                    language == "ar"
                ),
            )

            require(
                alignment.get("readyForPhraseGrouping") is True,
                f"Text alignment failed: {scene_id}"
            )

            grouping = group_phrases(
                alignment,
                profile_name=profile_name
            )

            require(
                grouping.get(
                    "groupingValidation", {}
                ).get("passed") is True,
                f"Subtitle grouping failed: {scene_id}"
            )

            groupings.append(grouping)

            report["cueCount"] = len(
                grouping["cues"]
            )

        scene_reports.append(report)

    # -------------------------------------------------
    # 4. INDEPENDENT SUBTITLE VERIFICATION
    # -------------------------------------------------

    subtitle_paths = {
        "srt": final_directory / "subtitles.srt",
        "ass": final_directory / "subtitles.ass",
        "report": final_directory / "subtitle_verification.json",
    }

    subtitle_files = {}

    if subtitle_enabled:

        subtitle_document = read_json(
            subtitle_paths["report"]
        )

        require(
            subtitle_document.get("success") is True
            and subtitle_document.get("subtitleEnabled") is True
            and subtitle_document.get("subtitleStatus") == "VERIFIED",
            "Invalid subtitle generation report."
        )

        require(
            subtitle_document.get("productionId") == production_id
            and subtitle_document.get("language") == language
            and subtitle_document.get("profileName") == profile_name,
            "Subtitle production configuration mismatch."
        )

        expected_resolution = {
            "width": configuration["width"],
            "height": configuration["height"],
            "fps": configuration["fps"],
        }

        require(
            subtitle_document.get("resolution")
            == expected_resolution,
            "Subtitle resolution mismatch."
        )

        require(
            subtitle_document.get("totalScenes")
            == configuration["totalScenes"]
            and subtitle_document.get("totalFrames")
            == configuration["totalFrames"],
            "Subtitle timeline mismatch."
        )

        require(
            close_number(
                subtitle_document.get("durationSeconds"),
                configuration["durationSeconds"]
            ),
            "Subtitle production duration mismatch."
        )

        original_reports = subtitle_document.get(
            "sceneReports", []
        )

        require(
            isinstance(original_reports, list)
            and len(original_reports) == len(scene_reports),
            "Subtitle scene coverage mismatch."
        )

        for actual, original in zip(
            scene_reports,
            original_reports
        ):
            for key in (
                "sceneId",
                "sceneOrder",
                "audioSha256",
                "narrationSha256",
                "cueCount",
            ):
                require(
                    actual[key] == original.get(key),
                    f"Subtitle scene mismatch: {actual['sceneId']} / {key}"
                )

        generation = {
            "success": True,
            "productionId": production_id,
            "language": language,
            "profileName": profile_name,
            "resolution": {
                "width": configuration["width"],
                "height": configuration["height"],
            },
            "fps": configuration["fps"],
            "totalScenes": configuration["totalScenes"],
            "totalFrames": configuration["totalFrames"],
            "durationSeconds": configuration["durationSeconds"],
            "cueCount": subtitle_document["cueCount"],
            "files": subtitle_document["files"],
        }

        subtitle_verification = verify_production_subtitles(
            manifest,
            groupings,
            generation,
            profile_name=profile_name,
            output_root=OUTPUT_ROOT,
        )

        require(
            subtitle_verification.get(
                "subtitleVerification", {}
            ).get("passed") is True,
            "Independent subtitle verification failed."
        )

        for name, path in subtitle_paths.items():
            subtitle_files[name] = file_metadata(path)

        subtitle_status = "VERIFIED"

    else:

        require(
            not any(
                path.exists() or path.is_symlink()
                for path in subtitle_paths.values()
            ),
            "Unexpected subtitle files in disabled production."
        )

        subtitle_verification = {
            "subtitleStatus": "SKIPPED",
            "subtitleEnabled": False,
        }

        subtitle_status = "SKIPPED"

    # -------------------------------------------------
    # 5. VERIFY VIDEO DID NOT CHANGE DURING INSPECTION
    # -------------------------------------------------

    video_after = file_metadata(video_path)

    require(
        video_before == video_after,
        "Final video changed during integrity verification."
    )

    # -------------------------------------------------
    # 6. CONSOLIDATED INTEGRITY REPORT
    # -------------------------------------------------

    warnings = []

    if not historical_fingerprint_verified:
        warnings.append({
            "code": "VIDEO_BASELINE_HASH_UNAVAILABLE",
            "message": (
                "Current video fingerprint calculated, "
                "but no trusted assembly-time fingerprint "
                "was supplied."
            ),
        })

    checks = {
        "productionIdentity": True,
        "manifestStructure": True,
        "sceneCoverage": True,
        "continuousTimeline": True,
        "canonicalFilePaths": True,
        "sceneVideoSizes": True,
        "independentMediaVerification": True,
        "audioFingerprints": True,
        "narrationFingerprints": True,
        "wordBoundaryTiming": True,
        "subtitleConfiguration": True,
        "subtitleVerificationOrExplicitSkip": True,
        "videoUnchangedDuringVerification": True,
    }

    return {
        "success": True,
        "schemaVersion": SCHEMA_VERSION,
        "engine": "production-integrity-verifier",
        **configuration,
        "subtitleEnabled": subtitle_enabled,
        "profileName": profile_name,
        "subtitleStatus": subtitle_status,
        "files": {
            "video": video_after,
            "manifest": file_metadata(manifest_path),
            "subtitles": subtitle_files,
        },
        "sceneReports": scene_reports,
        "mediaVerification": media_verification,
        "subtitleVerification": subtitle_verification,
        "fingerprintVerification": {
            "currentVideoSha256": video_after["sha256"],
            "historicalVideoFingerprintVerified":
                historical_fingerprint_verified,
            "videoUnchangedDuringVerification": True,
        },
        "integrityVerification": {
            "passed": True,
            "totalChecks": len(checks),
            "passedChecks": sum(checks.values()),
            "failedChecks": [],
            "checks": checks,
        },
        "warnings": warnings,
        "integrityStatus": "VERIFIED",
        "readyForQualityDecision": True,
        "readyForUpload": False,
        "processingSeconds": round(
            time.perf_counter() - started,
            3
        ),
    }
