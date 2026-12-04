import asyncio
import json
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import time

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException


app = FastAPI(
    title="Engineering Blender Renderer",
    version="1.0.0"
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("blender-service")

OUTPUT_ROOT = Path("/output")
APP_ROOT = Path("/app")

render_lock = asyncio.Lock()

TEMPLATES = {
    "wing": APP_ROOT / "templates/wing_scene.py"
}

SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080)
}

SUPPORTED_FPS = {24, 25, 30}

MAX_SCENE_SECONDS = 60
MAX_RENDER_SECONDS = 1800
MAX_ENCODING_SECONDS = 300


def validate_number(value, minimum, maximum, name):

    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not minimum <= value <= maximum
    ):
        raise ValueError(f"Invalid {name}")

    return float(value)


def validate_scene(scene):

    production_id = scene.get("productionId", "")
    scene_id = scene.get("sceneId", "")

    if not isinstance(production_id, str) or not re.fullmatch(
        r"video-[0-9]+", production_id
    ):
        raise ValueError("Invalid productionId")

    if not isinstance(scene_id, str) or not re.fullmatch(
        r"S[0-9]{3,}", scene_id
    ):
        raise ValueError("Invalid sceneId")

    if scene.get("renderer") != "blender":
        raise ValueError("Invalid renderer")

    if scene.get("language") not in ("en", "ar"):
        raise ValueError("Unsupported language")

    title = scene.get("title")

    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 200
    ):
        raise ValueError("Invalid title")

    resolution = scene.get("resolution", {})
    timing = scene.get("timing", {})

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    if any(type(v) is not int for v in (width, height, fps)):
        raise ValueError("Resolution and FPS must be integers")

    if (width, height) not in SUPPORTED_RESOLUTIONS:
        raise ValueError("Unsupported Blender resolution")

    if fps not in SUPPORTED_FPS:
        raise ValueError("Unsupported Blender FPS")

    frames = timing.get("totalFrames")

    if (
        type(frames) is not int
        or frames <= 0
        or frames > fps * MAX_SCENE_SECONDS
    ):
        raise ValueError("Invalid Blender frame count")

    if timing.get("fps") != fps:
        raise ValueError("FPS mismatch")

    audio_duration = validate_number(
        scene.get("audioDurationSeconds"),
        0.001,
        MAX_SCENE_SECONDS,
        "audio duration"
    )

    if scene.get("audioStatus") != "GENERATED":
        raise ValueError("Audio is not ready")

    if frames / fps < audio_duration:
        raise ValueError("Video is shorter than narration")

    visual = scene.get("visualData", {})

    if not isinstance(visual, dict):
        raise ValueError("Invalid visualData")

    template = visual.get("template")

    if template not in TEMPLATES:
        raise ValueError("Unknown Blender template")

    span = validate_number(
        visual.get("span", 2.0),
        0.1, 100,
        "wingspan"
    )

    validate_number(
        visual.get("rootChord", 0.4),
        0.01, span,
        "root chord"
    )

    validate_number(
        visual.get("tipChord", 0.25),
        0.01, span,
        "tip chord"
    )

    validate_number(
        visual.get("sweepDegrees", 10),
        -60, 60,
        "sweep angle"
    )

    validate_number(
        visual.get("dihedralDegrees", 5),
        -45, 45,
        "dihedral angle"
    )

    validate_number(
        visual.get("twistDegrees", -2),
        -20, 20,
        "twist angle"
    )

    naca = visual.get("naca", "2412")

    if not isinstance(naca, str) or not re.fullmatch(
        r"[0-9]{4}", naca
    ):
        raise ValueError("Invalid NACA designation")

    if not 1 <= int(naca[2:]) <= 40:
        raise ValueError("Unsupported airfoil thickness")

    if int(naca[0]) > 0 and int(naca[1]) == 0:
        raise ValueError("Invalid NACA camber position")

    return template


def probe_video(video_path):

    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,nb_frames,pix_fmt:format=duration,size",
        "-of", "json",
        str(video_path)
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
        timeout=30
    )

    data = json.loads(result.stdout)

    if not data.get("streams"):
        raise RuntimeError("No video stream found")

    stream = data["streams"][0]

    numerator, denominator = map(
        int,
        stream["r_frame_rate"].split("/")
    )

    return {
        "codec": stream["codec_name"],
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": numerator / denominator,
        "totalFrames": int(stream["nb_frames"]),
        "pixelFormat": stream["pix_fmt"],
        "duration": float(data["format"]["duration"]),
        "size": int(data["format"]["size"])
    }


def render_scene(scene, template):

    started = time.perf_counter()

    production_id = scene["productionId"]
    scene_id = scene["sceneId"]

    resolution = scene["resolution"]

    width = resolution["width"]
    height = resolution["height"]
    fps = resolution["fps"]

    total_frames = scene["timing"]["totalFrames"]

    audio_path = (
        OUTPUT_ROOT / production_id
        / "audio" / f"{scene_id}.mp3"
    )

    if (
        not audio_path.is_file()
        or audio_path.stat().st_size <= 0
    ):
        raise RuntimeError("Narration file is missing")

    output_directory = (
        OUTPUT_ROOT / production_id / "video"
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    final_path = output_directory / f"{scene_id}.mp4"

    temporary_output = (
        output_directory
        / f"{scene_id}-{uuid4().hex}.tmp.mp4"
    )

    try:

        with tempfile.TemporaryDirectory(
            prefix="blender-render-"
        ) as temporary_directory:

            work_dir = Path(temporary_directory)

            frames_dir = work_dir / "frames"
            frames_dir.mkdir()

            # Conservative temporary disk-space estimate.
            estimated_bytes = (
                width * height * 4 * total_frames
            )

            free_bytes = shutil.disk_usage(work_dir).free

            if free_bytes < estimated_bytes + 1073741824:
                raise RuntimeError(
                    "Insufficient temporary disk space"
                )

            input_path = work_dir / "scene.json"

            input_path.write_text(
                json.dumps(scene, ensure_ascii=False),
                encoding="utf-8"
            )

            environment = os.environ.copy()

            environment["BLENDER_SCENE_INPUT"] = str(
                input_path
            )

            environment["BLENDER_FRAME_OUTPUT"] = str(
                frames_dir / "frame_"
            )

            blender_command = [
                "xvfb-run",
                "-a",
                "-s", "-screen 0 1920x1080x24",
                "blender",
                "--background",
                "--factory-startup",
                "--threads", "4",
                "--python-exit-code", "1",
                "--python", str(TEMPLATES[template])
            ]

            logger.info(
                "Rendering %s/%s: %s frames",
                production_id,
                scene_id,
                total_frames
            )

            render_started = time.perf_counter()

            result = subprocess.run(
                blender_command,
                env=environment,
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                timeout=MAX_RENDER_SECONDS
            )

            if result.returncode != 0:

                logger.error(result.stdout[-8000:])
                logger.error(result.stderr[-8000:])

                raise RuntimeError("Blender rendering failed")

            blender_seconds = (
                time.perf_counter() - render_started
            )

            # Verify every expected frame exists.
            for frame_number in range(1, total_frames + 1):

                frame_path = (
                    frames_dir
                    / f"frame_{frame_number:04d}.png"
                )

                if (
                    not frame_path.is_file()
                    or frame_path.stat().st_size <= 0
                ):
                    raise RuntimeError(
                        f"Missing rendered frame {frame_number}"
                    )

            encoding_started = time.perf_counter()

            ffmpeg_command = [
                "ffmpeg",
                "-y",
                "-v", "error",
                "-framerate", str(fps),
                "-start_number", "1",
                "-i", str(frames_dir / "frame_%04d.png"),
                "-frames:v", str(total_frames),
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "18",
                "-threads", "4",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-an",
                str(temporary_output)
            ]

            subprocess.run(
                ffmpeg_command,
                capture_output=True,
                text=True,
                check=True,
                timeout=MAX_ENCODING_SECONDS
            )

            encoding_seconds = (
                time.perf_counter() - encoding_started
            )

            metadata = probe_video(temporary_output)

            if (
                metadata["codec"] != "h264"
                or metadata["width"] != width
                or metadata["height"] != height
                or metadata["fps"] != fps
                or metadata["totalFrames"] != total_frames
                or metadata["pixelFormat"] != "yuv420p"
                or metadata["size"] <= 0
            ):
                raise RuntimeError("Video verification failed")

            expected_duration = total_frames / fps

            if (
                not math.isfinite(metadata["duration"])
                or abs(
                    metadata["duration"] - expected_duration
                ) > 1 / fps
            ):
                raise RuntimeError("Video duration mismatch")

            if (
                metadata["duration"] + 0.001
                < scene["audioDurationSeconds"]
            ):
                raise RuntimeError(
                    "Video is shorter than narration"
                )

            os.replace(
                temporary_output,
                final_path
            )

        total_seconds = time.perf_counter() - started

        logger.info(
            "Completed %s in %.3f seconds",
            scene_id,
            total_seconds
        )

        return {
            "success": True,
            "productionId": production_id,
            "sceneId": scene_id,
            "renderer": "blender",
            "template": template,
            "renderEngine": "workbench",
            "videoFile": final_path.name,
            "videoPath": str(final_path),
            "relativeVideoPath": (
                f"{production_id}/video/{scene_id}.mp4"
            ),
            "videoSizeBytes": metadata["size"],
            "videoDurationSeconds": expected_duration,
            "probedDurationSeconds": metadata["duration"],
            "totalFrames": metadata["totalFrames"],
            "fps": metadata["fps"],
            "width": metadata["width"],
            "height": metadata["height"],
            "blenderRenderSeconds": round(blender_seconds, 3),
            "encodingSeconds": round(encoding_seconds, 3),
            "renderTimeSeconds": round(total_seconds, 3),
            "renderingThroughputFPS": round(
                total_frames / max(blender_seconds, 0.001),
                3
            ),
            "ffprobeVerified": True,
            "renderStatus": "RENDERED"
        }

    finally:

        temporary_output.unlink(missing_ok=True)


@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "service": "video-blender-service",
        "engine": "blender",
        "renderer": "workbench",
        "graphicsBackend": "llvmpipe",
        "templates": list(TEMPLATES.keys()),
        "rendering": render_lock.locked(),
        "maxConcurrentRenders": 1,
        "maxSceneSeconds": MAX_SCENE_SECONDS
    }


@app.post("/render")
async def render(scene: dict):

    try:
        template = validate_scene(scene)

    except (ValueError, TypeError, AttributeError) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    if render_lock.locked():

        raise HTTPException(
            status_code=429,
            detail="Blender renderer is busy"
        )

    async with render_lock:

        try:

            return await asyncio.to_thread(
                render_scene,
                scene,
                template
            )

        except Exception as error:

            logger.exception("Blender rendering failed")

            raise HTTPException(
                status_code=500,
                detail="Rendering failed. Check container logs."
            ) from error