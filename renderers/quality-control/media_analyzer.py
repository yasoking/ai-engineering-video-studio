
import json
import math
import re
import subprocess
import time

from pathlib import Path
from fractions import Fraction

from quality_policy import (
    get_policy,
    classify_loudness,
    classify_silence,
    summarize_findings,
)


class MediaAnalysisError(RuntimeError):
    pass


NUMBER = r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


def require(condition, message):
    if not condition:
        raise MediaAnalysisError(message)


def validate_media_path(video_path):
    root = Path("/output").resolve()
    path = Path(video_path).resolve()

    require(
        path.is_relative_to(root),
        "Media path must be inside /output.",
    )

    require(
        path.is_file(),
        f"Media file not found: {path}",
    )

    require(
        path.suffix.lower() == ".mp4",
        "Only MP4 production files are supported.",
    )

    require(
        path.stat().st_size > 0,
        "Media file is empty.",
    )

    return path


def run_command(command, timeout):
    started = time.monotonic()

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:
        raise MediaAnalysisError(
            f"{command[0]} exceeded its timeout."
        ) from exc

    except OSError as exc:
        raise MediaAnalysisError(
            f"Unable to execute {command[0]}: {exc}"
        ) from exc

    require(
        result.returncode == 0,
        f"{command[0]} failed: "
        f"{result.stderr[-4000:]}",
    )

    return {
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returnCode": result.returncode,
        "processingSeconds": round(
            time.monotonic() - started,
            3,
        ),
    }


def parse_number(value, name):
    try:
        number = float(value)

    except (TypeError, ValueError) as exc:
        raise MediaAnalysisError(
            f"Invalid measurement: {name}"
        ) from exc

    require(
        math.isfinite(number),
        f"Non-finite measurement: {name}",
    )

    return number


def parse_frame_rate(value):
    try:
        rate = Fraction(value)

    except (
        TypeError,
        ValueError,
        ZeroDivisionError,
    ) as exc:
        raise MediaAnalysisError(
            f"Invalid frame rate: {value}"
        ) from exc

    require(
        rate > 0,
        "Frame rate must be positive.",
    )

    return rate


def probe_media(video_path, quality="standard"):
    path = validate_media_path(video_path)
    policy = get_policy(quality)

    result = run_command(
        [
            "ffprobe",
            "-v", "error",
            "-count_frames",
            "-show_streams",
            "-show_format",
            "-of", "json",
            str(path),
        ],
        policy["execution"][
            "ffprobeTimeoutSeconds"
        ],
    )

    require(
        not result["stderr"].strip(),
        "FFprobe reported media errors.",
    )

    try:
        data = json.loads(result["stdout"])

    except json.JSONDecodeError as exc:
        raise MediaAnalysisError(
            "Invalid FFprobe JSON."
        ) from exc

    streams = data.get("streams", [])

    videos = [
        stream for stream in streams
        if stream.get("codec_type") == "video"
    ]

    audios = [
        stream for stream in streams
        if stream.get("codec_type") == "audio"
    ]

    require(
        len(videos) == 1,
        "Exactly one video stream is required.",
    )

    require(
        len(audios) == 1,
        "Exactly one audio stream is required.",
    )

    video = videos[0]
    audio = audios[0]

    fps = parse_frame_rate(
        video.get("avg_frame_rate")
    )

    video_duration = parse_number(
        video.get("duration"),
        "video duration",
    )

    audio_duration = parse_number(
        audio.get("duration"),
        "audio duration",
    )

    total_frames = int(
        video.get("nb_read_frames", 0)
    )

    require(
        total_frames > 0,
        "No decoded video frames.",
    )

    require(
        video_duration > 0
        and audio_duration > 0,
        "Invalid stream duration.",
    )

    require(
        video_duration <= policy["execution"][
            "maxDurationSeconds"
        ],
        "Production exceeds duration limit.",
    )

    return {
        "path": str(path),
        "sizeBytes": path.stat().st_size,
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": float(fps),
        "fpsNumerator": fps.numerator,
        "fpsDenominator": fps.denominator,
        "totalFrames": total_frames,
        "videoCodec": video.get("codec_name"),
        "audioCodec": audio.get("codec_name"),
        "pixelFormat": video.get("pix_fmt"),
        "colorRange": video.get("color_range"),
        "colorSpace": video.get("color_space"),
        "colorTransfer": video.get("color_transfer"),
        "colorPrimaries": video.get("color_primaries"),
        "audioSampleRate": int(
            audio.get("sample_rate", 0)
        ),
        "audioChannels": int(
            audio.get("channels", 0)
        ),
        "videoDurationSeconds": video_duration,
        "audioDurationSeconds": audio_duration,
        "containerDurationSeconds": parse_number(
            data["format"]["duration"],
            "container duration",
        ),
        "videoStartSeconds": parse_number(
            video.get("start_time", 0),
            "video start",
        ),
        "audioStartSeconds": parse_number(
            audio.get("start_time", 0),
            "audio start",
        ),
        "avDifferenceSeconds": round(
            abs(video_duration - audio_duration),
            9,
        ),
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def run_filter(
    video_path,
    filter_expression,
    media_type,
    policy,
):
    path = validate_media_path(video_path)

    threads = str(
        policy["execution"]["ffmpegThreads"]
    )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-nostats",
        "-loglevel", "info",
        "-xerror",
        "-threads", threads,
        "-filter_threads", threads,
        "-i", str(path),
    ]

    if media_type == "video":
        command.extend([
            "-map", "0:v:0",
            "-vf", filter_expression,
            "-an",
        ])

    elif media_type == "audio":
        command.extend([
            "-map", "0:a:0",
            "-af", filter_expression,
            "-vn",
        ])

    else:
        raise MediaAnalysisError(
            "Unsupported filter media type."
        )

    command.extend([
        "-f", "null", "-"
    ])

    return run_command(
        command,
        policy["execution"][
            "analysisTimeoutSeconds"
        ],
    )


def make_interval(start, end, duration):
    require(
        math.isfinite(start)
        and math.isfinite(end),
        "Invalid interval timestamp.",
    )

    require(
        0 <= start < end,
        "Invalid interval ordering.",
    )

    require(
        start < duration
        and end <= duration + 0.1,
        "Detected interval outside media.",
    )

    end = min(end, duration)

    return {
        "startSeconds": round(start, 6),
        "endSeconds": round(end, 6),
        "durationSeconds": round(
            end - start,
            6,
        ),
    }


def detect_black(
    video_path,
    duration,
    quality="standard",
):
    policy = get_policy(quality)
    settings = policy["blackDetection"]

    expression = (
        "blackdetect="
        f"d={settings['minimumDurationSeconds']}:"
        f"pix_th={settings['pixelThreshold']}:"
        f"pic_th={settings['pictureThreshold']}"
    )

    result = run_filter(
        video_path,
        expression,
        "video",
        policy,
    )

    pattern = (
        rf"black_start:\s*({NUMBER})\s+"
        rf"black_end:\s*({NUMBER})\s+"
        rf"black_duration:\s*({NUMBER})"
    )

    intervals = []

    for match in re.finditer(
        pattern,
        result["stderr"],
    ):
        start = float(match.group(1))
        end = float(match.group(2))

        interval = make_interval(
            start,
            end,
            duration,
        )

        interval["severity"] = "WARNING"
        intervals.append(interval)

    require(
        result["stderr"].count("black_start:")
        == len(intervals),
        "Unparsed black detection events.",
    )

    return {
        "detector": "blackdetect",
        "filter": expression,
        "intervalCount": len(intervals),
        "intervals": intervals,
        "severity": (
            "WARNING" if intervals else "PASS"
        ),
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def parse_boundary_intervals(
    log,
    prefix,
    duration,
):
    pattern = (
        rf"{prefix}_(start|end):\s*({NUMBER})"
    )

    intervals = []
    active_start = None

    for match in re.finditer(pattern, log):
        event = match.group(1)
        value = float(match.group(2))

        if event == "start":
            require(
                active_start is None,
                f"Duplicate {prefix} start.",
            )

            active_start = value

        else:
            require(
                active_start is not None,
                f"Unmatched {prefix} end.",
            )

            intervals.append(
                make_interval(
                    active_start,
                    value,
                    duration,
                )
            )

            active_start = None

    if active_start is not None:
        intervals.append(
            make_interval(
                active_start,
                duration,
                duration,
            )
        )

    return intervals


def detect_freeze(
    video_path,
    duration,
    quality="standard",
):
    policy = get_policy(quality)
    settings = policy["freezeDetection"]

    expression = (
        "freezedetect="
        f"n={settings['noiseThresholdDb']}dB:"
        f"d={settings['minimumDurationSeconds']}"
    )

    result = run_filter(
        video_path,
        expression,
        "video",
        policy,
    )

    intervals = parse_boundary_intervals(
        result["stderr"],
        "freeze",
        duration,
    )

    for interval in intervals:
        interval["severity"] = "WARNING"

    return {
        "detector": "freezedetect",
        "filter": expression,
        "intervalCount": len(intervals),
        "intervals": intervals,
        "severity": (
            "WARNING" if intervals else "PASS"
        ),
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def detect_silence(
    video_path,
    duration,
    quality="standard",
):
    policy = get_policy(quality)
    settings = policy["silenceDetection"]

    expression = (
        "silencedetect="
        f"noise={settings['noiseThresholdDb']}dB:"
        f"d={settings['minimumDetectionSeconds']}"
    )

    result = run_filter(
        video_path,
        expression,
        "audio",
        policy,
    )

    intervals = parse_boundary_intervals(
        result["stderr"],
        "silence",
        duration,
    )

    classified = [
        classify_silence(
            interval["startSeconds"],
            interval["endSeconds"],
            duration,
            quality,
        )
        for interval in intervals
    ]

    severity = "PASS"

    if any(
        item["severity"] == "FAIL"
        for item in classified
    ):
        severity = "FAIL"

    elif any(
        item["severity"] == "WARNING"
        for item in classified
    ):
        severity = "WARNING"

    total_silence = sum(
        item["durationSeconds"]
        for item in classified
    )

    return {
        "detector": "silencedetect",
        "filter": expression,
        "intervalCount": len(classified),
        "intervals": classified,
        "totalSilenceSeconds": round(
            total_silence,
            6,
        ),
        "silencePercentage": round(
            total_silence / duration * 100,
            4,
        ),
        "severity": severity,
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def measure_loudness(
    video_path,
    quality="standard",
):
    policy = get_policy(quality)
    settings = policy["loudness"]

    expression = (
        "loudnorm="
        f"I={settings['targetIntegratedLufs']}:"
        f"TP={settings['maximumTruePeakDbtp']}:"
        f"LRA={settings['targetLoudnessRangeLu']}:"
        "print_format=json"
    )

    result = run_filter(
        video_path,
        expression,
        "audio",
        policy,
    )

    matches = re.findall(
        r'\{[^{}]*"input_i"[^{}]*\}',
        result["stderr"],
        flags=re.DOTALL,
    )

    require(
        len(matches) == 1,
        "Unable to identify loudness measurements.",
    )

    data = json.loads(matches[0])

    required_fields = (
        "input_i",
        "input_tp",
        "input_lra",
        "input_thresh",
        "output_i",
        "output_tp",
        "output_lra",
        "output_thresh",
        "target_offset",
    )

    require(
        all(
            field in data
            for field in required_fields
        ),
        "Incomplete loudness measurements.",
    )

    # Silent audio can produce -inf.
    # Report it as a critical failure.

    input_i = float(data["input_i"])
    input_tp = float(data["input_tp"])

    if not (
        math.isfinite(input_i)
        and math.isfinite(input_tp)
    ):
        return {
            "detector": "loudnorm",
            "measurementValid": False,
            "reason": "Non-finite input loudness.",
            "severity": "FAIL",
            "normalizationRequired": False,
            "processingSeconds": result[
                "processingSeconds"
            ],
        }

    measurements = {
        field: parse_number(data[field], field)
        for field in required_fields
    }

    classification = classify_loudness(
        measurements["input_i"],
        measurements["input_tp"],
        quality,
    )

    return {
        "detector": "loudnorm",
        "filter": expression,
        "measurementValid": True,
        "inputIntegratedLufs": measurements[
            "input_i"
        ],
        "inputTruePeakDbtp": measurements[
            "input_tp"
        ],
        "inputLoudnessRangeLu": measurements[
            "input_lra"
        ],
        "inputThresholdLufs": measurements[
            "input_thresh"
        ],
        "estimatedOutputIntegratedLufs": measurements[
            "output_i"
        ],
        "estimatedOutputTruePeakDbtp": measurements[
            "output_tp"
        ],
        "estimatedOutputLoudnessRangeLu": measurements[
            "output_lra"
        ],
        "estimatedOutputThresholdLufs": measurements[
            "output_thresh"
        ],
        "targetOffset": measurements[
            "target_offset"
        ],
        "normalizationType": data.get(
            "normalization_type"
        ),
        "classification": classification,
        "normalizationRequired": classification[
            "normalizationRequired"
        ],
        "severity": classification["severity"],
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def verify_full_decode(
    video_path,
    quality="standard",
):
    path = validate_media_path(video_path)
    policy = get_policy(quality)

    result = run_command(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-nostats",
            "-v", "error",
            "-xerror",
            "-err_detect", "explode",
            "-threads", str(
                policy["execution"][
                    "ffmpegThreads"
                ]
            ),
            "-i", str(path),
            "-map", "0:v:0",
            "-map", "0:a:0",
            "-f", "null", "-",
        ],
        policy["execution"][
            "decodeTimeoutSeconds"
        ],
    )

    require(
        not result["stderr"].strip(),
        "Media decoding reported errors.",
    )

    return {
        "fullDecodeVerified": True,
        "decodeErrors": 0,
        "severity": "PASS",
        "processingSeconds": result[
            "processingSeconds"
        ],
    }


def analyze_media(
    video_path,
    quality="standard",
):
    started = time.monotonic()

    path = validate_media_path(video_path)
    policy = get_policy(quality)

    metadata = probe_media(
        path,
        quality,
    )

    duration = (
        metadata["totalFrames"]
        / metadata["fps"]
    )

    black = detect_black(
        path,
        duration,
        quality,
    )

    freeze = detect_freeze(
        path,
        duration,
        quality,
    )

    silence = detect_silence(
        path,
        duration,
        quality,
    )

    loudness = measure_loudness(
        path,
        quality,
    )

    decode = verify_full_decode(
        path,
        quality,
    )

    findings = [
        {
            "check": "blackDetection",
            "severity": black["severity"],
            "intervalCount": black[
                "intervalCount"
            ],
        },
        {
            "check": "freezeDetection",
            "severity": freeze["severity"],
            "intervalCount": freeze[
                "intervalCount"
            ],
        },
        {
            "check": "silenceDetection",
            "severity": silence["severity"],
            "intervalCount": silence[
                "intervalCount"
            ],
        },
        {
            "check": "audioLoudness",
            "severity": loudness["severity"],
        },
        {
            "check": "fullDecode",
            "severity": decode["severity"],
        },
    ]

    summary = summarize_findings(findings)

    # This is media analysis only.
    # The integrity verifier must run before
    # authorizing final export.

    summary["readyForFinalExport"] = False
    summary["readyForUpload"] = False

    return {
        "success": True,
        "schemaVersion": "1.0",
        "engine": "ffmpeg-media-analyzer",
        "quality": quality,
        "policyVersion": policy[
            "policyVersion"
        ],
        "media": metadata,
        "blackDetection": black,
        "freezeDetection": freeze,
        "silenceDetection": silence,
        "loudness": loudness,
        "decodeVerification": decode,
        "findings": findings,
        "analysisSummary": summary,
        "mediaAnalysisStatus": "COMPLETED",
        "readyForIntegrityVerification": True,
        "readyForFinalExport": False,
        "readyForUpload": False,
        "processingSeconds": round(
            time.monotonic() - started,
            3,
        ),
    }
