
import json
import math
import re
import os
import uuid
import time
import subprocess

from pathlib import Path
from fractions import Fraction

from integrity_verifier import (
    safe_file,
    sha256_file,
    read_json,
)

from media_verifier import verify_final_video
from media_analyzer import analyze_media
from quality_policy import get_policy


OUTPUT_ROOT = Path("/output")
SCHEMA_VERSION = "1.0"


class AudioNormalizationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise AudioNormalizationError(message)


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

    except subprocess.TimeoutExpired as exc:
        raise AudioNormalizationError(
            "FFmpeg operation timed out."
        ) from exc

    except OSError as exc:
        raise AudioNormalizationError(
            f"FFmpeg execution failed: {exc}"
        ) from exc

    require(
        result.returncode == 0,
        f"FFmpeg failed: {result.stderr[-4000:]}"
    )

    return result


def extract_loudnorm_json(log):

    candidates = re.findall(
        r"\{[^{}]*\}",
        log,
        flags=re.DOTALL,
    )

    for candidate in reversed(candidates):

        try:
            data = json.loads(candidate)

        except json.JSONDecodeError:
            continue

        if "input_i" in data and "output_i" in data:
            return data

    raise AudioNormalizationError(
        "Missing loudnorm measurement report."
    )


def finite_measurement(data, key):

    try:
        value = float(data[key])

    except (KeyError, TypeError, ValueError) as exc:
        raise AudioNormalizationError(
            f"Invalid loudness measurement: {key}"
        ) from exc

    require(
        math.isfinite(value),
        f"Non-finite loudness measurement: {key}"
    )

    return value


def measure_audio(
    source,
    target_i,
    target_tp,
    target_lra,
):

    filter_string = (
        f"loudnorm=I={target_i}"
        f":TP={target_tp}"
        f":LRA={target_lra}"
        ":print_format=json"
    )

    result = run_command([
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-nostats",
        "-xerror",
        "-i", str(source),
        "-map", "0:a:0",
        "-vn",
        "-af", filter_string,
        "-f", "null",
        "-",
    ])

    data = extract_loudnorm_json(
        result.stderr
    )

    return {
        "integratedLufs":
            finite_measurement(data, "input_i"),
        "truePeakDbtp":
            finite_measurement(data, "input_tp"),
        "loudnessRangeLu":
            finite_measurement(data, "input_lra"),
        "thresholdLufs":
            finite_measurement(data, "input_thresh"),
        "targetOffset":
            finite_measurement(data, "target_offset"),
    }


def decoded_frame_hashes(path):

    result = run_command([
        "ffmpeg",
        "-v", "error",
        "-nostdin",
        "-xerror",
        "-i", str(path),
        "-map", "0:v:0",
        "-an",
        "-c:v", "rawvideo",
        "-threads:v", "1",
        "-f", "framehash",
        "-hash", "sha256",
        "-",
    ])

    hashes = []

    for line in result.stdout.splitlines():

        line = line.strip()

        if not line or line.startswith("#"):
            continue

        digest = line.split(",")[-1].strip()

        require(
            re.fullmatch(r"[a-fA-F0-9]{64}", digest)
            is not None,
            "Invalid decoded frame fingerprint."
        )

        hashes.append(digest.lower())

    require(
        len(hashes) > 0,
        "No decoded video frames."
    )

    return hashes


def validate_quality_report(report):

    require(
        isinstance(report, dict),
        "Invalid quality report."
    )

    require(
        report.get("success") is True
        and report.get("schemaVersion") == "1.0"
        and report.get("engine")
        == "production-quality-processor",
        "Unsupported quality processor report."
    )

    require(
        report.get("qualityControlStatus")
        == "NORMALIZATION_REQUIRED"
        and report.get("nextAction")
        == "NORMALIZE_AUDIO"
        and report.get("readyForNormalization") is True,
        "Audio normalization is not authorized."
    )

    require(
        report.get("consistencyVerification", {})
        .get("passed") is True,
        "Production consistency not verified."
    )

    require(
        report.get("integrityVerification", {})
        .get("integrityVerification", {})
        .get("passed") is True,
        "Production integrity not verified."
    )

    production_id = report.get("productionId")

    require(
        isinstance(production_id, str)
        and re.fullmatch(
            r"video-[0-9]{1,40}",
            production_id
        ),
        "Invalid production identity."
    )

    plan = report.get("normalizationPlan")

    require(
        isinstance(plan, dict)
        and plan.get("required") is True
        and plan.get("strategy") == "two-pass"
        and plan.get("preserveVideoStream") is True,
        "Invalid normalization plan."
    )

    expected_source = (
        OUTPUT_ROOT
        / production_id
        / "final"
        / "final_video.mp4"
    )

    require(
        plan.get("sourceVideoPath")
        == str(expected_source),
        "Incorrect normalization source path."
    )

    source = safe_file(expected_source)

    source_hash = plan.get("sourceVideoSha256")

    require(
        isinstance(source_hash, str)
        and re.fullmatch(r"[a-f0-9]{64}", source_hash),
        "Invalid source fingerprint."
    )

    require(
        sha256_file(source) == source_hash,
        "Source video fingerprint mismatch."
    )

    return production_id, source, plan


def normalize_audio(
    quality_report,
    test_mode=False,
):

    started = time.perf_counter()

    require(
        type(test_mode) is bool,
        "test_mode must be boolean."
    )

    production_id, source, plan = (
        validate_quality_report(quality_report)
    )

    quality = quality_report["quality"]
    policy = get_policy(quality)

    final_directory = source.parent

    manifest_path = (
        final_directory / "assembly_manifest.json"
    )

    manifest_document = read_json(manifest_path)
    manifest = manifest_document["assemblyManifest"]

    require(
        manifest["productionId"] == production_id
        and manifest["quality"] == quality,
        "Manifest configuration mismatch."
    )

    protected_files = [
        quality_report["files"]["video"],
        quality_report["files"]["manifest"],
        *quality_report["files"]["subtitles"].values(),
    ]

    def verify_protected_files():

        for metadata in protected_files:

            path = safe_file(metadata["path"])

            require(
                sha256_file(path)
                == metadata["sha256"],
                f"Protected file changed: {path.name}"
            )

    verify_protected_files()

    frames = manifest["totalFrames"]
    fps = manifest["resolution"]["fps"]

    require(
        type(frames) is int and frames > 0,
        "Invalid frame count."
    )

    require(
        type(fps) is int
        and fps in (24, 25, 30, 60),
        "Invalid frame rate."
    )

    require(
        frames == quality_report["totalFrames"]
        and fps == quality_report["resolution"]["fps"],
        "Quality report timeline mismatch."
    )

    sample_rate = 48000

    sample_count = round(
        Fraction(frames * sample_rate, fps)
    )

    target_i = float(
        policy["loudness"]["targetIntegratedLufs"]
    )

    maximum_tp = float(
        policy["loudness"]["maximumTruePeakDbtp"]
    )

    target_lra = float(
        policy["loudness"]["targetLoudnessRangeLu"]
    )

    # Reserve 0.5 dB for AAC encoding headroom.
    normalization_tp = maximum_tp - 0.5

    require(
        plan["targetIntegratedLufs"] == target_i
        and plan["maximumTruePeakDbtp"] == maximum_tp,
        "Normalization policy mismatch."
    )

    if test_mode:

        output_directory = (
            OUTPUT_ROOT
            / "quality-module-test"
            / "automatic-normalization"
            / uuid.uuid4().hex
        )

        output_directory.mkdir(
            parents=True,
            exist_ok=False,
        )

    else:

        output_directory = final_directory

    destination = (
        output_directory / "normalized_video.mp4"
    )

    report_path = (
        output_directory / "normalization_report.json"
    )

    require(
        not destination.exists()
        and not destination.is_symlink()
        and not report_path.exists()
        and not report_path.is_symlink(),
        "Normalization output already exists."
    )

    temporary = output_directory / (
        f".normalization-{uuid.uuid4().hex}.mp4"
    )

    temporary_report = output_directory / (
        f".report-{uuid.uuid4().hex}.tmp"
    )

    published = False

    try:

        # PASS 1:
        # Measure using the same targets as pass 2.

        measurement = measure_audio(
            source,
            target_i,
            normalization_tp,
            target_lra,
        )

        # PASS 2:
        # Apply measured normalization.

        audio_filter = (
            f"loudnorm=I={target_i}"
            f":TP={normalization_tp}"
            f":LRA={target_lra}"
            f":measured_I={measurement['integratedLufs']}"
            f":measured_TP={measurement['truePeakDbtp']}"
            f":measured_LRA={measurement['loudnessRangeLu']}"
            f":measured_thresh={measurement['thresholdLufs']}"
            f":offset={measurement['targetOffset']}"
            ":linear=true"
            ":print_format=json"
            f",aresample={sample_rate}"
            f",apad=whole_len={sample_count}"
            f",atrim=end_sample={sample_count}"
            ",asetpts=N/SR/TB"
        )

        execution = run_command([
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-nostats",
            "-xerror",
            "-n",
            "-i", str(source),
            "-map", "0:v:0",
            "-map", "0:a:0",
            "-c:v", "copy",
            "-af", audio_filter,
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", str(sample_rate),
            "-ac", "2",
            "-video_track_timescale", "90000",
            "-movflags", "+faststart",
            str(temporary),
        ])

        normalization_data = extract_loudnorm_json(
            execution.stderr
        )

        # Verify actual encoded media.

        media_verification = verify_final_video(
            temporary,
            manifest,
        )

        require(
            media_verification.get("passed") is True
            and not media_verification.get("failedChecks"),
            "Normalized media verification failed."
        )

        # Independently analyze encoded loudness
        # and all other media quality findings.

        analysis = analyze_media(
            str(temporary),
            quality,
        )

        require(
            analysis.get("success") is True,
            "Normalized media analysis failed."
        )

        loudness = analysis["loudness"]

        require(
            loudness.get("measurementValid") is True
            and loudness.get("severity") == "PASS"
            and loudness.get("normalizationRequired")
            is False,
            "Encoded audio does not satisfy loudness policy."
        )

        summary = analysis["analysisSummary"]

        require(
            summary["criticalFailures"] == 0
            and summary["warnings"] == 0
            and summary["normalizationFindings"] == 0
            and summary["passedFindings"]
            == summary["totalFindings"],
            "Normalized output has unresolved quality findings."
        )

        # Verify every decoded video frame.

        original_hashes = decoded_frame_hashes(source)
        normalized_hashes = decoded_frame_hashes(temporary)

        require(
            len(original_hashes) == frames
            and len(normalized_hashes) == frames,
            "Decoded frame count mismatch."
        )

        require(
            original_hashes == normalized_hashes,
            "Normalized video contains modified frames."
        )

        verify_protected_files()

        output_hash = sha256_file(temporary)
        output_size = temporary.stat().st_size

        # Consolidated normalization report.

        result = {
            "success": True,
            "schemaVersion": SCHEMA_VERSION,
            "engine": "ffmpeg-audio-normalizer",
            "productionId": production_id,
            "quality": quality,
            "testMode": test_mode,
            "strategy": "two-pass",
            "normalizationType":
                normalization_data["normalization_type"],
            "sourceVideoPath": str(source),
            "sourceVideoSha256":
                plan["sourceVideoSha256"],
            "normalizedVideoPath": str(destination),
            "normalizedVideoSha256": output_hash,
            "sizeBytes": output_size,
            "targets": {
                "integratedLufs": target_i,
                "normalizationTruePeakDbtp":
                    normalization_tp,
                "maximumAcceptedTruePeakDbtp":
                    maximum_tp,
                "loudnessRangeLu": target_lra,
            },
            "firstPass": measurement,
            "secondPass": normalization_data,
            "before": {
                "integratedLufs":
                    measurement["integratedLufs"],
                "truePeakDbtp":
                    measurement["truePeakDbtp"],
                "loudnessRangeLu":
                    measurement["loudnessRangeLu"],
            },
            "after": {
                "integratedLufs":
                    loudness["inputIntegratedLufs"],
                "truePeakDbtp":
                    loudness["inputTruePeakDbtp"],
                "loudnessRangeLu":
                    loudness["inputLoudnessRangeLu"],
            },
            "audioConfiguration": {
                "codec": "aac",
                "sampleRate": sample_rate,
                "channels": 2,
                "bitrate": "192k",
                "targetPCMSamplesPerChannel":
                    sample_count,
            },
            "frameVerification": {
                "originalFrames": len(original_hashes),
                "normalizedFrames": len(normalized_hashes),
                "identicalFrames": frames,
                "allFramesIdentical": True,
            },
            "mediaVerification": media_verification,
            "mediaAnalysis": analysis,
            "originalProductionPreserved": True,
            "normalizationStatus": "COMPLETED",
            "qualityControlStatus": "PASSED",
            "readyForFinalExport": not test_mode,
            "readyForUpload": False,
            "normalizationReportPath": str(report_path),
            "processingSeconds": round(
                time.perf_counter() - started,
                3,
            ),
        }

        # The analysis was performed on the temporary
        # file, which will now be published.

        result["mediaAnalysis"]["media"]["path"] = (
            str(destination)
        )

        with temporary_report.open(
            "x",
            encoding="utf-8",
        ) as file:

            json.dump(
                result,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary, destination)
        published = True

        os.replace(temporary_report, report_path)

        return result

    except Exception:

        if published and destination.exists():
            destination.unlink()

        raise

    finally:

        if temporary.exists():
            temporary.unlink()

        if temporary_report.exists():
            temporary_report.unlink()
