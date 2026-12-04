
import hashlib
import json
import re
import shutil
import subprocess
import time
import uuid

from pathlib import Path

from quality_processor import process_quality
from audio_normalizer import normalize_audio
from media_verifier import verify_final_video
from media_analyzer import analyze_media


OUTPUT_ROOT = Path("/output")
SCHEMA_VERSION = "1.0"

EXPORT_MODES = {
    "clean",
    "burned",
    "both",
}


class FinalExportError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise FinalExportError(message)


def sha256_file(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as handle:
        for chunk in iter(
            lambda: handle.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def run_command(command, timeout=3600):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FinalExportError(
            f"Export command failed: {exc}"
        ) from exc

    require(
        result.returncode == 0,
        f"FFmpeg command failed: {result.stderr[-4000:]}"
    )

    return result.stdout


def validate_file(path):
    path = Path(path).resolve()

    require(
        path.is_relative_to(OUTPUT_ROOT.resolve()),
        "File outside permitted output directory."
    )

    require(
        path.is_file(),
        f"Required file does not exist: {path}"
    )

    require(
        path.stat().st_size > 0,
        f"Empty file: {path}"
    )

    return path


def read_json(path):
    return json.loads(
        validate_file(path).read_text(
            encoding="utf-8"
        )
    )


def probe_color(path):
    result = run_command([
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        (
            "stream=color_range,color_space,"
            "color_transfer,color_primaries"
        ),
        "-of", "json",
        str(path),
    ], timeout=120)

    streams = json.loads(result).get("streams", [])

    require(
        len(streams) == 1,
        "Unable to verify video color metadata."
    )

    stream = streams[0]

    return {
        "range": stream.get("color_range"),
        "matrix": stream.get("color_space"),
        "transfer": stream.get("color_transfer"),
        "primaries": stream.get("color_primaries"),
    }


def audio_fingerprint(path):
    result = run_command([
        "ffmpeg",
        "-v", "error",
        "-nostdin",
        "-xerror",
        "-i", str(path),
        "-map", "0:a:0",
        "-c:a", "copy",
        "-f", "hash",
        "-hash", "sha256",
        "-"
    ])

    result = result.strip()

    require(
        re.fullmatch(
            r"SHA256=[a-fA-F0-9]{64}",
            result
        ) is not None,
        "Invalid audio stream fingerprint."
    )

    return result.split("=", 1)[1].lower()


def export_clean(source, destination):
    shutil.copyfile(source, destination)

    require(
        sha256_file(source)
        == sha256_file(destination),
        "Clean export differs from verified source."
    )


def export_burned(
    source,
    destination,
    subtitle_path,
    color
):
    subtitle_path = validate_file(subtitle_path)

    require(
        re.fullmatch(
            r"/output/[A-Za-z0-9_./-]+\.ass",
            str(subtitle_path)
        ) is not None,
        "Unsafe subtitle path."
    )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-n",
        "-xerror",
        "-i", str(source),
        "-map", "0:v:0",
        "-map", "0:a:0",
        "-vf",
        f"ass={subtitle_path}:shaping=complex",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-threads", "4",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
    ]

    if color["matrix"] == "bt709":
        command += [
            "-colorspace", "bt709"
        ]

    if color["transfer"] == "bt709":
        command += [
            "-color_trc", "bt709"
        ]

    if color["primaries"] == "bt709":
        command += [
            "-color_primaries", "bt709"
        ]

    command += [
        "-c:a", "copy",
        "-video_track_timescale", "90000",
        "-movflags", "+faststart",
        str(destination),
    ]

    run_command(command)


def verify_export(
    path,
    manifest,
    quality,
    expected_audio_hash,
    expected_color
):
    path = validate_file(path)

    media = verify_final_video(
        path,
        manifest
    )

    require(
        media.get("passed") is True,
        "Final media verification failed."
    )

    analysis = analyze_media(
        str(path),
        quality
    )

    require(
        analysis.get("success") is True,
        "Final media analysis failed."
    )

    require(
        analysis["analysisSummary"][
            "qualityControlStatus"
        ] == "PASSED",
        "Export failed final quality policy."
    )

    actual_audio_hash = audio_fingerprint(path)

    require(
        actual_audio_hash == expected_audio_hash,
        "Export modified the verified audio stream."
    )

    actual_color = probe_color(path)

    require(
        actual_color == expected_color,
        "Export changed source color metadata."
    )

    return {
        "success": True,
        "filename": path.name,
        "sizeBytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "audioStreamSha256": actual_audio_hash,
        "audioStreamPreserved": True,
        "colorMetadataPreserved": True,
        "color": actual_color,
        "mediaVerification": media,
        "mediaAnalysis": analysis,
        "verificationPassed": True,
    }


def export_final(
    production_id,
    export_mode="both",
    subtitle_enabled=True,
    profile_name="educational",
    test_mode=False,
):
    started = time.monotonic()

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-\d+",
            production_id
        ) is not None,
        "Invalid production identity."
    )

    require(
        isinstance(export_mode, str)
        and export_mode in EXPORT_MODES,
        "Invalid export mode."
    )

    require(
        type(subtitle_enabled) is bool,
        "subtitle_enabled must be boolean."
    )

    require(
        type(test_mode) is bool,
        "test_mode must be boolean."
    )

    require(
        subtitle_enabled
        or export_mode == "clean",
        "Burned export requires enabled subtitles."
    )

    production_dir = OUTPUT_ROOT / production_id
    final_dir = production_dir / "final"

    original_video = validate_file(
        final_dir / "final_video.mp4"
    )

    manifest_path = validate_file(
        final_dir / "assembly_manifest.json"
    )

    manifest_document = read_json(manifest_path)
    manifest = manifest_document["assemblyManifest"]

    require(
        manifest["productionId"] == production_id,
        "Assembly manifest identity mismatch."
    )

    protected_files = [
        original_video,
        manifest_path,
    ]

    if subtitle_enabled:
        protected_files.extend([
            validate_file(final_dir / "subtitles.ass"),
            validate_file(final_dir / "subtitles.srt"),
            validate_file(
                final_dir / "subtitle_verification.json"
            ),
        ])

    for scene in manifest["scenes"]:
        scene_id = scene["sceneId"]

        require(
            re.fullmatch(r"S\d{3,}", scene_id)
            is not None,
            "Invalid scene identity."
        )

        protected_files.append(
            validate_file(
                production_dir / "audio"
                / f"{scene_id}.mp3"
            )
        )

        protected_files.append(
            validate_file(
                production_dir / "audio"
                / f"{scene_id}.timing.json"
            )
        )

    original_hashes = {
        str(path): sha256_file(path)
        for path in protected_files
    }

    if test_mode:
        delivery_dir = (
            OUTPUT_ROOT
            / "quality-module-test"
            / "automatic-final-export"
            / uuid.uuid4().hex
        )
    else:
        delivery_dir = production_dir / "delivery"

    require(
        not delivery_dir.exists(),
        "Delivery directory already exists."
    )

    delivery_dir.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    staging_dir = (
        delivery_dir.parent
        / f".export-{uuid.uuid4().hex}"
    )

    staging_dir.mkdir()

    try:
        quality_report = process_quality(
            production_id,
            subtitle_enabled=subtitle_enabled,
            profile_name=profile_name,
            expected_video_sha256=original_hashes[
                str(original_video)
            ],
            write_report=False,
        )

        require(
            quality_report.get("success") is True,
            "Quality processing failed."
        )

        require(
            quality_report[
                "consistencyVerification"
            ]["passed"] is True,
            "Production consistency failed."
        )

        require(
            quality_report[
                "integrityVerification"
            ]["success"] is True,
            "Production integrity failed."
        )

        decision = quality_report["qualityDecision"]

        require(
            decision["criticalFailures"] == 0
            and decision["warnings"] == 0
            and decision["requiresReview"] is False,
            "Production requires manual review."
        )

        normalization_report = None

        if decision["normalizationRequired"]:
            require(
                quality_report[
                    "readyForNormalization"
                ] is True,
                "Normalization is not authorized."
            )

            normalization_report = normalize_audio(
                quality_report,
                test_mode=test_mode,
            )

            require(
                normalization_report["success"] is True
                and normalization_report[
                    "qualityControlStatus"
                ] == "PASSED"
                and normalization_report[
                    "normalizationStatus"
                ] == "COMPLETED"
                and normalization_report[
                    "frameVerification"
                ]["allFramesIdentical"] is True,
                "Audio normalization verification failed."
            )

            source = validate_file(
                normalization_report[
                    "normalizedVideoPath"
                ]
            )

            require(
                sha256_file(source)
                == normalization_report[
                    "normalizedVideoSha256"
                ],
                "Normalized video fingerprint mismatch."
            )

        else:
            require(
                decision["qualityControlStatus"]
                == "PASSED"
                and quality_report[
                    "readyForFinalExport"
                ] is True,
                "Final export is not authorized."
            )

            source = original_video

        source_hash = sha256_file(source)
        source_color = probe_color(source)

        require(
            source_color["range"] == "tv",
            "Source must use limited color range."
        )

        require(
            source_color["matrix"] == "bt709",
            "Source must use verified BT.709 matrix."
        )

        source_audio_hash = audio_fingerprint(source)

        quality = quality_report["quality"]
        exports = {}

        if export_mode in ("clean", "both"):
            path = staging_dir / "clean_video.mp4"

            export_clean(source, path)

            exports["clean"] = verify_export(
                path,
                manifest,
                quality,
                source_audio_hash,
                source_color,
            )

        if export_mode in ("burned", "both"):
            path = staging_dir / "subtitled_video.mp4"

            export_burned(
                source,
                path,
                final_dir / "subtitles.ass",
                source_color,
            )

            exports["burned"] = verify_export(
                path,
                manifest,
                quality,
                source_audio_hash,
                source_color,
            )

        require(
            sha256_file(source) == source_hash,
            "Verified source changed during export."
        )

        for path, fingerprint in original_hashes.items():
            require(
                sha256_file(path) == fingerprint,
                f"Protected production file changed: {path}"
            )

        for result in exports.values():

            final_path = str(
                delivery_dir / result["filename"]
            )

            result["absolutePath"] = final_path

            analysis = result.get("mediaAnalysis")

            require(
                isinstance(analysis, dict),
                "Export media analysis is missing."
            )

            media = analysis.get("media")

            require(
                isinstance(media, dict),
                "Export media metadata is missing."
            )

            require(
                media.get("path") == str(
                    staging_dir / result["filename"]
                ),
                "Unexpected export media analysis path."
            )

            media["path"] = final_path

        warnings = []

        if (
            source_color["transfer"] is None
            or source_color["primaries"] is None
        ):
            warnings.append(
                "Source transfer characteristics or "
                "color primaries are unspecified. "
                "No unsupported metadata was assigned."
            )

        report = {
            "success": True,
            "schemaVersion": SCHEMA_VERSION,
            "engine": "ffmpeg-final-exporter",
            "productionId": production_id,
            "testMode": test_mode,
            "quality": quality,
            "language": quality_report["language"],
            "exportMode": export_mode,
            "subtitleEnabled": subtitle_enabled,
            "profileName": profile_name,
            "normalizationApplied": (
                normalization_report is not None
            ),
            "sourceVideoPath": str(source),
            "sourceVideoSha256": source_hash,
            "sourceColor": source_color,
            "totalFrames": manifest["totalFrames"],
            "durationSeconds": manifest["durationSeconds"],
            "exports": exports,
            "originalProductionPreserved": True,
            "allExportsVerified": True,
            "warnings": warnings,
            "exportStatus": "COMPLETED",
            "readyForDelivery": not test_mode,
            "readyForUpload": False,
            "manualPublicationApprovalRequired": True,
            "deliveryDirectory": str(delivery_dir),
            "exportReportPath": str(
                delivery_dir / "export_report.json"
            ),
            "processingSeconds": round(
                time.monotonic() - started,
                3
            ),
        }

        (staging_dir / "export_report.json").write_text(
            json.dumps(
                report,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        require(
            not delivery_dir.exists(),
            "Delivery directory conflict."
        )

        staging_dir.rename(delivery_dir)

        return report

    except Exception:
        shutil.rmtree(
            staging_dir,
            ignore_errors=True
        )
        raise
