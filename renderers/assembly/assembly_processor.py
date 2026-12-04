# =====================================================
# PROFESSIONAL V2 - FFMPEG ASSEMBLY PROCESSOR
# =====================================================

import json
import os
import shutil
import subprocess
import tempfile
import time
import wave

from fractions import Fraction
from pathlib import Path

from manifest_validator import validate_manifest


SAMPLE_RATE = 48000
AUDIO_CHANNELS = 2
SAMPLE_WIDTH = 2

FFMPEG_TIMEOUT = 7200
FFPROBE_TIMEOUT = 600

ENCODING_PROFILES = {
    "draft": {
        "crf": 23,
        "preset": "veryfast",
    },
    "standard": {
        "crf": 20,
        "preset": "fast",
    },
    "professional": {
        "crf": 18,
        "preset": "medium",
    },
    "premium": {
        "crf": 16,
        "preset": "medium",
    },
}


class AssemblyError(RuntimeError):
    pass


# =====================================================
# 1. SUBPROCESS UTILITIES
# =====================================================

def require(condition, message):

    if not condition:
        raise AssemblyError(message)


def run_command(command, timeout=FFMPEG_TIMEOUT):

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

        raise AssemblyError(
            f"Command timed out: {command[0]}"
        ) from exc

    except OSError as exc:

        raise AssemblyError(
            f"Unable to execute: {command[0]}"
        ) from exc

    if result.returncode != 0:

        raise AssemblyError(
            f"{command[0]} failed: "
            f"{result.stderr[-6000:]}"
        )

    return result.stdout


def probe_media(path, count_frames=False):

    command = [
        "ffprobe",
        "-v", "error",
    ]

    if count_frames:

        command.append("-count_frames")

    command.extend([
        "-show_streams",
        "-show_format",
        "-of", "json",
        str(path),
    ])

    output = run_command(
        command,
        timeout=FFPROBE_TIMEOUT,
    )

    try:

        return json.loads(output)

    except json.JSONDecodeError as exc:

        raise AssemblyError(
            f"Invalid FFprobe response: {path}"
        ) from exc


def get_stream(probe, stream_type):

    streams = [
        stream
        for stream in probe.get("streams", [])
        if stream.get("codec_type") == stream_type
    ]

    require(
        len(streams) == 1,
        f"Expected exactly one {stream_type} stream."
    )

    return streams[0]


def get_frame_count(stream):

    value = stream.get("nb_read_frames")

    require(
        value is not None
        and str(value).isdigit(),
        "Unable to determine decoded frame count."
    )

    return int(value)


def get_frame_rate(stream):

    try:

        return Fraction(
            stream["r_frame_rate"]
        )

    except (
        KeyError,
        ValueError,
        ZeroDivisionError,
    ) as exc:

        raise AssemblyError(
            "Invalid video frame rate."
        ) from exc


# =====================================================
# 2. VERIFY ORIGINAL SCENE FILES
# =====================================================

def verify_scene_sources(scene, resolution):

    scene_id = scene["sceneId"]

    video_probe = probe_media(
        scene["videoPath"],
        count_frames=True,
    )

    video = get_stream(
        video_probe,
        "video",
    )

    require(
        video.get("codec_name") == "h264",
        f"{scene_id}: Unexpected video codec."
    )

    require(
        video.get("width") == resolution["width"]
        and video.get("height") == resolution["height"],
        f"{scene_id}: Video resolution mismatch."
    )

    require(
        get_frame_rate(video) == resolution["fps"],
        f"{scene_id}: Video FPS mismatch."
    )

    require(
        get_frame_count(video) == scene["totalFrames"],
        f"{scene_id}: Video frame count mismatch."
    )

    audio_probe = probe_media(
        scene["audioPath"]
    )

    audio = get_stream(
        audio_probe,
        "audio",
    )

    require(
        audio.get("codec_name") == "mp3",
        f"{scene_id}: Expected MP3 narration."
    )

    actual_audio_duration = float(
        audio.get("duration")
        or audio_probe["format"]["duration"]
    )

    require(
        abs(
            actual_audio_duration
            - scene["audioDurationSeconds"]
        ) <= 0.05,
        f"{scene_id}: Narration duration mismatch."
    )

    require(
        actual_audio_duration
        <= scene["durationSeconds"] + 0.001,
        f"{scene_id}: Narration exceeds timeline."
    )

    return {
        "pixelFormat": video.get("pix_fmt"),
        "colorRange": video.get("color_range"),
        "actualAudioDurationSeconds":
            actual_audio_duration,
    }


# =====================================================
# 3. NORMALIZE SCENE VIDEO
# =====================================================

def normalize_video(
    scene,
    resolution,
    profile,
    source_metadata,
    output_path,
):

    fps = resolution["fps"]
    width = resolution["width"]
    height = resolution["height"]
    frames = scene["totalFrames"]

    pixel_format = (
        source_metadata.get("pixelFormat") or ""
    )

    color_range = source_metadata.get(
        "colorRange"
    )

    if (
        color_range == "pc"
        or pixel_format.startswith("yuvj")
    ):

        input_range = "full"

    elif color_range == "tv":

        input_range = "limited"

    else:

        input_range = "auto"

    video_filter = ",".join([
        (
            f"scale={width}:{height}:"
            f"in_range={input_range}:"
            "out_range=limited"
        ),
        "format=yuv420p",
        f"fps={fps}",
        f"trim=end_frame={frames}",
        f"setpts=N/({fps}*TB)",
        "setsar=1",
    ])

    run_command([
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-xerror",
        "-nostdin",
        "-y",

        "-i", scene["videoPath"],

        "-map", "0:v:0",
        "-an",

        "-vf", video_filter,
        "-frames:v", str(frames),

        "-c:v", "libx264",
        "-preset", profile["preset"],
        "-crf", str(profile["crf"]),

        "-pix_fmt", "yuv420p",
        "-color_range", "tv",

        "-threads", "4",

        "-video_track_timescale", "90000",

        str(output_path),
    ])

    require(
        output_path.is_file()
        and output_path.stat().st_size > 0,
        "Normalized video was not created."
    )

    probe = probe_media(
        output_path,
        count_frames=True,
    )

    video = get_stream(probe, "video")

    require(
        get_frame_count(video) == frames,
        "Normalized video frame count mismatch."
    )

    require(
        video.get("pix_fmt") == "yuv420p"
        and video.get("color_range") == "tv",
        "Video color normalization failed."
    )


# =====================================================
# 4. NORMALIZE ORIGINAL NARRATION
# =====================================================

def normalize_audio(
    scene,
    fps,
    output_path,
):

    samples = (
        scene["totalFrames"] * SAMPLE_RATE
    ) // fps

    require(
        samples * fps
        == scene["totalFrames"] * SAMPLE_RATE,
        "Noninteger audio sample count."
    )

    audio_filter = ",".join([
        f"aresample={SAMPLE_RATE}",
        (
            "aformat="
            "sample_fmts=s16:"
            "channel_layouts=stereo"
        ),
        f"apad=whole_len={samples}",
        f"atrim=end_sample={samples}",
        "asetpts=N/SR/TB",
    ])

    run_command([
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-xerror",
        "-nostdin",
        "-y",

        "-i", scene["audioPath"],

        "-map", "0:a:0",
        "-vn",

        "-af", audio_filter,

        "-c:a", "pcm_s16le",
        "-ar", str(SAMPLE_RATE),
        "-ac", str(AUDIO_CHANNELS),

        str(output_path),
    ])

    with wave.open(
        str(output_path), "rb"
    ) as audio:

        require(
            audio.getnframes() == samples,
            "Normalized audio sample count mismatch."
        )

        require(
            audio.getframerate() == SAMPLE_RATE
            and audio.getnchannels() == AUDIO_CHANNELS
            and audio.getsampwidth() == SAMPLE_WIDTH,
            "Normalized audio format mismatch."
        )

    return samples


# =====================================================
# 5. CONCATENATE PCM AUDIO WITHOUT RE-ENCODING
# =====================================================

def concatenate_audio(
    audio_files,
    output_path,
    expected_samples,
):

    written_samples = 0

    with wave.open(
        str(output_path), "wb"
    ) as output:

        output.setnchannels(AUDIO_CHANNELS)
        output.setsampwidth(SAMPLE_WIDTH)
        output.setframerate(SAMPLE_RATE)

        for audio_path in audio_files:

            with wave.open(
                str(audio_path), "rb"
            ) as source:

                require(
                    source.getnchannels()
                    == AUDIO_CHANNELS

                    and source.getsampwidth()
                    == SAMPLE_WIDTH

                    and source.getframerate()
                    == SAMPLE_RATE,

                    "Incompatible PCM audio file."
                )

                while True:

                    data = source.readframes(65536)

                    if not data:
                        break

                    output.writeframesraw(data)

                    written_samples += (
                        len(data)
                        // (
                            AUDIO_CHANNELS
                            * SAMPLE_WIDTH
                        )
                    )

    require(
        written_samples == expected_samples,
        "Combined PCM sample count mismatch."
    )

    with wave.open(
        str(output_path), "rb"
    ) as combined:

        require(
            combined.getnframes()
            == expected_samples,
            "Combined WAV header mismatch."
        )

    return written_samples


# =====================================================
# 6. CONCATENATE VIDEO AND ENCODE AAC ONCE
# =====================================================

def create_final_video(
    concat_path,
    audio_path,
    output_path,
):

    run_command([
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-xerror",
        "-nostdin",
        "-y",

        "-f", "concat",
        "-safe", "1",
        "-i", str(concat_path),

        "-i", str(audio_path),

        "-map", "0:v:0",
        "-map", "1:a:0",

        "-c:v", "copy",

        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", str(SAMPLE_RATE),
        "-ac", str(AUDIO_CHANNELS),

        "-video_track_timescale", "90000",

        "-movflags", "+faststart",
        str(output_path),
    ])

    require(
        output_path.is_file()
        and output_path.stat().st_size > 0,
        "Final video was not created."
    )


# =====================================================
# 7. MAIN ASSEMBLY PIPELINE
# =====================================================

def assemble_production(raw_manifest):

    started = time.monotonic()

    manifest = validate_manifest(
        raw_manifest
    )

    production_id = manifest["productionId"]
    resolution = manifest["resolution"]
    fps = resolution["fps"]

    profile = ENCODING_PROFILES[
        manifest["quality"]
    ]

    output_directory = Path(
        manifest["output"]["directory"]
    )

    final_video = Path(
        manifest["output"]["videoPath"]
    )

    final_manifest = Path(
        manifest["output"]["manifestPath"]
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    require(
        not final_video.exists()
        and not final_manifest.exists(),
        "Final production output already exists."
    )

    # Conservative initial disk-space check.
    source_bytes = manifest[
        "manifestValidation"
    ]["totalSourceVideoBytes"]

    pcm_bytes = (
        manifest["totalFrames"]
        * SAMPLE_RATE
        // fps
        * AUDIO_CHANNELS
        * SAMPLE_WIDTH
    )

    minimum_free_bytes = max(
        512 * 1024 * 1024,
        source_bytes * 4 + pcm_bytes * 3,
    )

    require(
        shutil.disk_usage(
            output_directory
        ).free >= minimum_free_bytes,
        "Insufficient free disk space."
    )

    scene_results = []

    with tempfile.TemporaryDirectory(
        prefix=".assembly-",
        dir=output_directory,
    ) as temporary_directory:

        workspace = Path(
            temporary_directory
        )

        video_files = []
        audio_files = []

        total_samples = 0

        for scene in manifest["scenes"]:

            scene_started = time.monotonic()

            scene_id = scene["sceneId"]

            print(
                f"[{production_id}] "
                f"Processing {scene_id}",
                flush=True,
            )

            source_metadata = verify_scene_sources(
                scene,
                resolution,
            )

            index = scene["sceneOrder"]

            normalized_video = (
                workspace
                / f"scene_{index:06d}.mp4"
            )

            normalized_audio = (
                workspace
                / f"scene_{index:06d}.wav"
            )

            normalize_video(
                scene,
                resolution,
                profile,
                source_metadata,
                normalized_video,
            )

            samples = normalize_audio(
                scene,
                fps,
                normalized_audio,
            )

            video_files.append(
                normalized_video
            )

            audio_files.append(
                normalized_audio
            )

            total_samples += samples

            scene_results.append({
                "sceneId": scene_id,
                "sceneOrder": index,
                "totalFrames": scene["totalFrames"],
                "audioSamples": samples,
                "durationSeconds":
                    scene["durationSeconds"],
                "sourceVerified": True,
                "videoNormalized": True,
                "audioNormalized": True,
                "processingSeconds": round(
                    time.monotonic()
                    - scene_started,
                    3,
                ),
            })

        # ---------------------------------------------
        # Generate safe video concatenation list
        # ---------------------------------------------

        concat_path = (
            workspace / "video_concat.txt"
        )




        # Exact-duration concatenation using cumulative
        # frame boundaries to prevent timestamp drift.

        require(
            len(video_files) == len(manifest["scenes"]),
            "Video concatenation scene count mismatch."
        )

        concat_content = "ffconcat version 1.0\n"

        cumulative_frames = 0
        previous_boundary_us = 0

        for scene, video_path in zip(
            manifest["scenes"],
            video_files,
        ):

            cumulative_frames += scene["totalFrames"]

            boundary_us = round(
                Fraction(
                    cumulative_frames * 1000000,
                    fps,
                )
            )

            duration_us = (
                boundary_us - previous_boundary_us
            )

            require(
                duration_us > 0,
                "Invalid concatenation duration."
            )

            seconds, microseconds = divmod(
                duration_us,
                1000000,
            )

            duration_text = (
                f"{seconds}.{microseconds:06d}"
            )

            concat_content += (
                f"file '{video_path.name}'\n"
                f"duration {duration_text}\n"
            )

            previous_boundary_us = boundary_us

            print(
                f"[{production_id}] "
                f"Concat {scene['sceneId']}: "
                f"duration={duration_text}s, "
                f"boundary={boundary_us}us",
                flush=True,
            )

        require(
            cumulative_frames == manifest["totalFrames"],
            "Concatenation frame count mismatch."
        )

        concat_path.write_text(
            concat_content,
            encoding="utf-8",
        )

        # ---------------------------------------------
        # Combine exact PCM audio samples
        # ---------------------------------------------

        expected_samples = (
            manifest["totalFrames"]
            * SAMPLE_RATE
            // fps
        )

        require(
            total_samples == expected_samples,
            "Production audio sample count mismatch."
        )

        combined_audio = (
            workspace / "combined_audio.wav"
        )

        concatenate_audio(
            audio_files,
            combined_audio,
            expected_samples,
        )

        # ---------------------------------------------
        # Create final temporary MP4
        # ---------------------------------------------

        temporary_video = (
            workspace / "final_video.mp4"
        )

        create_final_video(
            concat_path,
            combined_audio,
            temporary_video,
        )

        # ---------------------------------------------
        # Independent verification module
        # Implemented in Step 26.5
        # ---------------------------------------------

        from media_verifier import verify_final_video

        verification = verify_final_video(
            temporary_video,
            manifest,
        )

        require(
            verification.get("passed") is True,
            "Final media verification failed."
        )

        result = {
            "success": True,
            "schemaVersion": "2.0",

            "productionId": production_id,
            "title": manifest["title"],
            "language": manifest["language"],
            "quality": manifest["quality"],

            "totalScenes": manifest["totalScenes"],
            "totalFrames": manifest["totalFrames"],
            "durationSeconds":
                manifest["durationSeconds"],

            "resolution": resolution,

            "videoCodec": "h264",
            "audioCodec": "aac",
            "pixelFormat": "yuv420p",
            "colorRange": "tv",

            "audioSampleRate": SAMPLE_RATE,
            "audioChannels": AUDIO_CHANNELS,
            "totalAudioSamples": expected_samples,

            "videoPath": str(final_video),

            "relativeVideoPath": (
                f"{production_id}/final/"
                "final_video.mp4"
            ),

            "manifestPath": str(final_manifest),

            "sizeBytes":
                temporary_video.stat().st_size,

            "sceneResults": scene_results,
            "manifestValidation":
                manifest["manifestValidation"],

            "verification": verification,

            "assemblySeconds": round(
                time.monotonic() - started,
                3,
            ),

            "assemblyStatus": "COMPLETED",
            "productionStatus": "ASSEMBLED",

            "readyForSubtitles": True,
            "readyForUpload": False,
        }

        manifest_document = {
            "assemblyManifest": manifest,
            "assemblyResult": result,
        }

        temporary_manifest = (
            workspace / "assembly_manifest.json"
        )

        temporary_manifest.write_text(
            json.dumps(
                manifest_document,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        # Publish only after successful verification.
        os.replace(
            temporary_video,
            final_video,
        )

        try:

            os.replace(
                temporary_manifest,
                final_manifest,
            )

        except OSError:

            final_video.unlink(
                missing_ok=True
            )

            raise

    return result