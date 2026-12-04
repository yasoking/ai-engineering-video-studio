# =====================================================
# PROFESSIONAL V2 - INDEPENDENT MEDIA VERIFIER
# =====================================================

import json
import math
import struct
import subprocess
import time

from fractions import Fraction
from pathlib import Path


PROBE_TIMEOUT = 1800
DECODE_TIMEOUT = 7200

SAMPLE_RATE = 48000
AAC_FRAME_SAMPLES = 1024


class MediaVerificationError(RuntimeError):
    pass


# =====================================================
# 1. GENERAL UTILITIES
# =====================================================

def require(condition, message):

    if not condition:
        raise MediaVerificationError(message)


def run_command(command, timeout):

    try:

        result = subprocess.run(
            [str(arg) for arg in command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:

        raise MediaVerificationError(
            f"{command[0]} verification timed out."
        ) from exc

    except OSError as exc:

        raise MediaVerificationError(
            f"Unable to execute {command[0]}."
        ) from exc

    require(
        result.returncode == 0,
        f"{command[0]} verification failed: "
        f"{result.stderr[-6000:]}"
    )

    require(
        not result.stderr.strip(),
        f"{command[0]} reported decoding errors: "
        f"{result.stderr[-6000:]}"
    )

    return result.stdout


def parse_number(value, field):

    try:

        number = float(value)

    except (TypeError, ValueError, OverflowError) as exc:

        raise MediaVerificationError(
            f"Invalid numeric metadata: {field}"
        ) from exc

    require(
        math.isfinite(number),
        f"Nonfinite metadata: {field}"
    )

    return number


def parse_fraction(value, field):

    try:

        return Fraction(value)

    except (
        TypeError,
        ValueError,
        ZeroDivisionError,
    ) as exc:

        raise MediaVerificationError(
            f"Invalid fractional metadata: {field}"
        ) from exc


# =====================================================
# 2. INDEPENDENT FFPROBE INSPECTION
# =====================================================

def probe_final_media(path):

    output = run_command(
        [
            "ffprobe",
            "-v", "error",
            "-count_frames",
            "-show_streams",
            "-show_format",
            "-of", "json",
            str(path),
        ],
        timeout=PROBE_TIMEOUT,
    )

    try:

        return json.loads(output)

    except json.JSONDecodeError as exc:

        raise MediaVerificationError(
            "Invalid FFprobe JSON response."
        ) from exc


# =====================================================
# 3. VERIFY MP4 FAST START
# =====================================================

def inspect_mp4_boxes(path):

    file_size = path.stat().st_size

    boxes = []

    with path.open("rb") as file:

        offset = 0

        while offset < file_size:

            require(
                len(boxes) < 100000,
                "Excessive MP4 box count."
            )

            require(
                file_size - offset >= 8,
                "Incomplete MP4 box header."
            )

            file.seek(offset)

            header = file.read(8)

            size, box_type = struct.unpack(
                ">I4s",
                header,
            )

            header_size = 8

            if size == 1:

                extended_size = file.read(8)

                require(
                    len(extended_size) == 8,
                    "Invalid extended MP4 box size."
                )

                size = struct.unpack(
                    ">Q",
                    extended_size,
                )[0]

                header_size = 16

            elif size == 0:

                size = file_size - offset

            require(
                size >= header_size
                and offset + size <= file_size,
                "Invalid MP4 box boundaries."
            )

            boxes.append({
                "type": box_type.decode(
                    "ascii",
                    errors="replace",
                ),
                "offset": offset,
                "size": size,
            })

            offset += size

    box_types = [
        box["type"]
        for box in boxes
    ]

    require(
        "ftyp" in box_types,
        "Missing MP4 file-type box."
    )

    require(
        box_types.count("moov") == 1,
        "Expected exactly one MP4 moov box."
    )

    require(
        "mdat" in box_types,
        "Missing MP4 media-data box."
    )

    moov_offset = next(
        box["offset"]
        for box in boxes
        if box["type"] == "moov"
    )

    mdat_offset = next(
        box["offset"]
        for box in boxes
        if box["type"] == "mdat"
    )

    require(
        moov_offset < mdat_offset,
        "MP4 Fast Start verification failed."
    )

    return {
        "fastStartVerified": True,
        "moovOffset": moov_offset,
        "mdatOffset": mdat_offset,
        "topLevelBoxCount": len(boxes),
    }


# =====================================================
# 4. VERIFY EVERY VIDEO FRAME TIMESTAMP
# =====================================================

def verify_frame_timestamps(
    path,
    expected_frames,
    fps,
    time_base,
):

    output = run_command(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp",
            "-of", "json",
            str(path),
        ],
        timeout=PROBE_TIMEOUT,
    )

    try:

        frames = json.loads(output)["frames"]

    except (
        json.JSONDecodeError,
        KeyError,
        TypeError,
    ) as exc:

        raise MediaVerificationError(
            "Unable to inspect frame timestamps."
        ) from exc

    require(
        len(frames) == expected_frames,
        "Frame timestamp count mismatch."
    )

    require(
        time_base > 0,
        "Invalid video time base."
    )

    # Allow at most one container timestamp tick.
    tolerance = time_base

    maximum_error = Fraction(0)

    previous_timestamp = None

    for index, frame in enumerate(frames):

        try:

            timestamp = int(
                frame["best_effort_timestamp"]
            )

        except (
            KeyError,
            ValueError,
            TypeError,
        ) as exc:

            raise MediaVerificationError(
                f"Missing timestamp at frame {index}."
            ) from exc

        if previous_timestamp is not None:

            require(
                timestamp > previous_timestamp,
                f"Nonmonotonic timestamp at frame {index}."
            )

        actual_time = timestamp * time_base

        expected_time = Fraction(index, fps)

        error = abs(
            actual_time - expected_time
        )

        require(
            error <= tolerance,
            f"Frame timing mismatch at frame {index}: "
            f"{float(error):.9f} seconds."
        )

        maximum_error = max(
            maximum_error,
            error,
        )

        previous_timestamp = timestamp

    return {
        "constantFrameTimingVerified": True,
        "timestampCount": len(frames),
        "maximumTimestampErrorSeconds":
            float(maximum_error),
        "timestampToleranceSeconds":
            float(tolerance),
    }


# =====================================================
# 5. COMPLETE MEDIA DECODING
# =====================================================

def verify_complete_decode(path):

    started = time.monotonic()

    run_command(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-xerror",
            "-err_detect", "explode",
            "-nostdin",

            "-i", str(path),

            "-map", "0:v:0",
            "-map", "0:a:0",

            "-f", "null",
            "-",
        ],
        timeout=DECODE_TIMEOUT,
    )

    return {
        "fullDecodeVerified": True,
        "videoDecodeVerified": True,
        "audioDecodeVerified": True,
        "decodeSeconds": round(
            time.monotonic() - started,
            3,
        ),
    }


# =====================================================
# 6. MAIN FINAL VIDEO VERIFICATION
# =====================================================

def verify_final_video(path, manifest):

    started = time.monotonic()

    path = Path(path)

    require(
        path.is_file(),
        "Final video file does not exist."
    )

    require(
        path.stat().st_size > 0,
        "Final video file is empty."
    )

    resolution = manifest["resolution"]

    expected_width = resolution["width"]
    expected_height = resolution["height"]
    expected_fps = resolution["fps"]

    expected_frames = manifest["totalFrames"]

    expected_duration = (
        expected_frames / expected_fps
    )

    expected_audio_samples = (
        expected_frames * SAMPLE_RATE
        // expected_fps
    )

    probe = probe_final_media(path)

    streams = probe.get("streams", [])

    video_streams = [
        stream
        for stream in streams
        if stream.get("codec_type") == "video"
    ]

    audio_streams = [
        stream
        for stream in streams
        if stream.get("codec_type") == "audio"
    ]

    require(
        len(streams) == 2
        and len(video_streams) == 1
        and len(audio_streams) == 1,
        "Expected exactly one video and one audio stream."
    )

    video = video_streams[0]
    audio = audio_streams[0]

    container = probe.get("format", {})

    # -------------------------------------------------
    # 7. EXTRACT ACTUAL VIDEO METADATA
    # -------------------------------------------------

    actual_frames = video.get(
        "nb_read_frames"
    )

    require(
        actual_frames is not None
        and str(actual_frames).isdigit(),
        "Unable to determine final frame count."
    )

    actual_frames = int(actual_frames)

    actual_fps = parse_fraction(
        video.get("r_frame_rate"),
        "video.r_frame_rate",
    )

    average_fps = parse_fraction(
        video.get("avg_frame_rate"),
        "video.avg_frame_rate",
    )

    video_time_base = parse_fraction(
        video.get("time_base"),
        "video.time_base",
    )

    video_duration = parse_number(
        video.get("duration"),
        "video.duration",
    )

    audio_duration = parse_number(
        audio.get("duration"),
        "audio.duration",
    )

    container_duration = parse_number(
        container.get("duration"),
        "format.duration",
    )

    video_start = parse_number(
        video.get("start_time"),
        "video.start_time",
    )

    audio_start = parse_number(
        audio.get("start_time"),
        "audio.start_time",
    )

    # -------------------------------------------------
    # 8. TIMING TOLERANCES
    # -------------------------------------------------

    video_tolerance = max(
        0.001,
        float(video_time_base),
    )

    # Permit at most two AAC frame durations
    # plus one millisecond of container rounding.
    audio_tolerance = (
        2 * AAC_FRAME_SAMPLES
        / SAMPLE_RATE
        + 0.001
    )

    audio_video_difference = abs(
        audio_duration - video_duration
    )

    # -------------------------------------------------
    # 9. METADATA VALIDATION CHECKS
    # -------------------------------------------------

    checks = {

        "fileExists":
            path.is_file(),

        "fileNotEmpty":
            path.stat().st_size > 0,

        "mp4Container":
            "mp4" in container.get(
                "format_name", ""
            ).split(","),

        "videoCodec":
            video.get("codec_name") == "h264",

        "audioCodec":
            audio.get("codec_name") == "aac",

        "width":
            video.get("width") == expected_width,

        "height":
            video.get("height") == expected_height,

        "frameRate":
            actual_fps == expected_fps,

        "averageFrameRate":
            average_fps == expected_fps,

        "exactFrameCount":
            actual_frames == expected_frames,

        "pixelFormat":
            video.get("pix_fmt") == "yuv420p",

        "limitedColorRange":
            video.get("color_range") == "tv",

        "squarePixels":
            video.get("sample_aspect_ratio") == "1:1",

        "audioSampleRate":
            str(audio.get("sample_rate")) == "48000",

        "audioChannels":
            audio.get("channels") == 2,

        "videoDuration":
            abs(
                video_duration - expected_duration
            ) <= video_tolerance,

        "audioDuration":
            abs(
                audio_duration - expected_duration
            ) <= audio_tolerance,

        "containerDuration":
            abs(
                container_duration - expected_duration
            ) <= audio_tolerance,

        "videoStartTime":
            abs(video_start) <= video_tolerance,

        "audioStartTime":
            abs(audio_start) <= audio_tolerance,

        "audioVideoSynchronization":
            audio_video_difference <= audio_tolerance,
    }

    failed_checks = [
        name
        for name, passed in checks.items()
        if not passed
    ]

    require(
        not failed_checks,
        "Final metadata verification failed: "
        + ", ".join(failed_checks)
    )

    # -------------------------------------------------
    # 10. VERIFY FRAME TIMESTAMPS
    # -------------------------------------------------

    timestamp_result = verify_frame_timestamps(
        path,
        expected_frames,
        expected_fps,
        video_time_base,
    )

    checks["constantFrameTiming"] = True

    # -------------------------------------------------
    # 11. VERIFY FAST START
    # -------------------------------------------------

    fast_start_result = inspect_mp4_boxes(path)

    checks["fastStart"] = True

    # -------------------------------------------------
    # 12. VERIFY COMPLETE DECODING
    # -------------------------------------------------

    decode_result = verify_complete_decode(path)

    checks["fullVideoDecode"] = True
    checks["fullAudioDecode"] = True

    # -------------------------------------------------
    # 13. RETURN VERIFIED MEDIA REPORT
    # -------------------------------------------------

    return {

        "passed": True,

        "ffprobeVerified": True,

        "totalChecks": len(checks),

        "passedChecks": sum(
            bool(value)
            for value in checks.values()
        ),

        "failedChecks": [],

        "checks": checks,

        "video": {

            "codec": video["codec_name"],

            "width": video["width"],
            "height": video["height"],

            "fps": float(actual_fps),

            "totalFrames": actual_frames,

            "durationSeconds": video_duration,

            "pixelFormat": video["pix_fmt"],

            "colorRange": video["color_range"],

            "startSeconds": video_start,

            "timeBase": str(video_time_base),
        },

        "audio": {

            "codec": audio["codec_name"],

            "sampleRate": int(
                audio["sample_rate"]
            ),

            "channels": audio["channels"],

            "durationSeconds": audio_duration,

            "startSeconds": audio_start,

            "expectedPCMSamplesPerChannel":
                expected_audio_samples,
        },

        "synchronization": {

            "passed": True,

            "expectedDurationSeconds":
                expected_duration,

            "videoDurationSeconds":
                video_duration,

            "audioDurationSeconds":
                audio_duration,

            "audioVideoDifferenceSeconds":
                round(audio_video_difference, 9),

            "audioVideoDifferenceMilliseconds":
                round(
                    audio_video_difference * 1000,
                    6,
                ),

            "maximumAllowedDifferenceMilliseconds":
                round(
                    audio_tolerance * 1000,
                    6,
                ),
        },

        "container": {

            "durationSeconds":
                container_duration,

            "sizeBytes":
                path.stat().st_size,

            **fast_start_result,
        },

        "frameTiming": timestamp_result,

        "decode": decode_result,

        "verificationSeconds": round(
            time.monotonic() - started,
            3,
        ),
    }