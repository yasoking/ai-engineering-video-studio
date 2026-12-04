import asyncio
import json
import logging
import math
import os
import re
import subprocess
import tempfile
import time
import shutil

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException


app = FastAPI(
    title="Engineering Manim Renderer",
    version="1.0.0"
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("manim-service")

OUTPUT_ROOT = Path("/output")
APP_ROOT = Path("/app")

render_lock = asyncio.Lock()

TEMPLATES = {
    "equation": {
        "file": APP_ROOT / "templates/equation_scene.py",
        "class": "EquationScene"
    }
}

SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160)
}

SUPPORTED_FPS = {24, 25, 30, 60}

ALLOWED_COLORS = {
    "white", "blue", "green",
    "orange", "yellow", "red"
}

ALLOWED_LATEX_COMMANDS = {
    "frac", "dfrac", "tfrac",
    "sqrt", "rho", "alpha", "beta",
    "gamma", "delta", "theta", "lambda",
    "mu", "sigma", "omega", "phi",
    "psi", "pi", "epsilon", "eta",
    "Delta", "Sigma", "Omega", "Gamma",
    "sum", "int", "infty", "partial",
    "cdot", "times", "div", "pm",
    "leq", "geq", "neq", "approx",
    "propto", "rightarrow", "Rightarrow",
    "leftarrow", "leftrightarrow",
    "left", "right", "sin", "cos",
    "tan", "log", "ln", "exp",
    "lim", "min", "max", "text",
    "mathrm", "mathbf", "mathit",
    "vec", "hat", "bar", "dot",
    "ddot", "overline", "underbrace",
    "nabla", "tau", "zeta", "xi",
    "kappa", "chi", "nu", "varepsilon",
    "varphi", "circ", "quad", "qquad"
}


def validate_latex(latex):

    if not isinstance(latex, str):
        raise ValueError("LaTeX must be a string")

    if not latex.strip() or len(latex) > 1000:
        raise ValueError("Invalid LaTeX length")

    if not re.fullmatch(
        r"[A-Za-z0-9\\{}\[\]_^+\-*/=().,<>| !:]+",
        latex
    ):
        raise ValueError(
            "Unsupported characters in LaTeX"
        )

    commands = re.findall(
        r"\\([A-Za-z]+)",
        latex
    )

    for command in commands:
        if command not in ALLOWED_LATEX_COMMANDS:
            raise ValueError(
                f"Unsupported LaTeX command: {command}"
            )

    if re.search(
        r"\\(?![A-Za-z ])",
        latex
    ):
        raise ValueError(
            "Unsupported LaTeX escape sequence"
        )

    depth = 0

    for character in latex:
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1

        if depth < 0 or depth > 20:
            raise ValueError("Invalid LaTeX braces")

    if depth != 0:
        raise ValueError("Unbalanced LaTeX braces")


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

    if scene.get("renderer") != "manim":
        raise ValueError("Invalid renderer")

    if scene.get("language") not in ("ar", "en"):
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

    if (width, height) not in SUPPORTED_RESOLUTIONS:
        raise ValueError("Unsupported resolution")

    if fps not in SUPPORTED_FPS:
        raise ValueError("Unsupported FPS")

    frames = timing.get("totalFrames")

    if (
        type(frames) is not int
        or frames <= 0
        or frames > 36000
    ):
        raise ValueError("Invalid frame count")

    if timing.get("fps") != fps:
        raise ValueError("FPS mismatch")

    audio_duration = scene.get(
        "audioDurationSeconds"
    )

    if (
        type(audio_duration) not in (int, float)
        or not math.isfinite(audio_duration)
        or audio_duration <= 0
    ):
        raise ValueError("Invalid audio duration")

    if scene.get("audioStatus") != "GENERATED":
        raise ValueError("Audio is not ready")

    if frames / fps < audio_duration:
        raise ValueError(
            "Animation is shorter than narration"
        )

    visual_data = scene.get("visualData", {})

    if not isinstance(visual_data, dict):
        raise ValueError("Invalid visualData")

    template = visual_data.get("template")

    if template not in TEMPLATES:
        raise ValueError(
            "Unknown or missing Manim template"
        )

    equations = visual_data.get("equations")

    if (
        not isinstance(equations, list)
        or not 1 <= len(equations) <= 10
    ):
        raise ValueError(
            "Provide between 1 and 10 equations"
        )

    if frames // len(equations) < 4:
        raise ValueError(
            "Scene is too short for its equations"
        )

    for equation in equations:

        if not isinstance(equation, dict):
            raise ValueError("Invalid equation object")

        validate_latex(equation.get("latex"))

        if equation.get(
            "color", "white"
        ) not in ALLOWED_COLORS:
            raise ValueError("Unsupported equation color")

        explanation = equation.get(
            "explanation", ""
        )

        if (
            not isinstance(explanation, str)
            or len(explanation) > 300
        ):
            raise ValueError("Invalid explanation")

    return template


def probe_video(video_path):

    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration,size",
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
        "duration": float(data["format"]["duration"]),
        "size": int(data["format"]["size"])
    }


def render_scene(scene, template):

    started = time.perf_counter()

    production_id = scene["productionId"]
    scene_id = scene["sceneId"]

    resolution = scene["resolution"]
    timing = scene["timing"]

    width = resolution["width"]
    height = resolution["height"]
    fps = resolution["fps"]
    target_frames = timing["totalFrames"]

    audio_path = (
        OUTPUT_ROOT / production_id
        / "audio" / f"{scene_id}.mp3"
    )

    if (
        not audio_path.is_file()
        or audio_path.stat().st_size <= 0
    ):
        raise RuntimeError(
            "Narration file is missing or empty"
        )

    output_directory = (
        OUTPUT_ROOT / production_id / "video"
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    final_path = (
        output_directory / f"{scene_id}.mp4"
    )

    temporary_output = (
        output_directory
        / f"{scene_id}-{uuid4().hex}.tmp.mp4"
    )

    template_config = TEMPLATES[template]

    try:

        with tempfile.TemporaryDirectory(
            prefix="manim-render-"
        ) as temporary_directory:

            work_dir = Path(temporary_directory)

            input_path = work_dir / "scene.json"
            media_dir = work_dir / "media"

            input_path.write_text(
                json.dumps(
                    scene,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

            environment = os.environ.copy()

            environment["MANIM_SCENE_INPUT"] = (
                str(input_path)
            )

            command = [
                "manim",
                "render",
                "--renderer", "cairo",
                "--format", "mp4",
                "--resolution", f"{width},{height}",
                "--fps", str(fps),
                "--media_dir", str(media_dir),
                "--output_file", "rendered_scene.mp4",
                "--disable_caching",
                str(template_config["file"]),
                template_config["class"]
            ]

            logger.info(
                "Rendering %s/%s",
                production_id,
                scene_id
            )

            result = subprocess.run(
                command,
                env=environment,
                cwd=str(work_dir),
                capture_output=True,
                text=True,
                timeout=900
            )

            if result.returncode != 0:
                logger.error(result.stderr[-8000:])

                raise RuntimeError(
                    "Manim rendering failed. Check container logs."
                )

            candidates = list(
                media_dir.rglob("rendered_scene.mp4")
            )

            if len(candidates) != 1:
                raise RuntimeError(
                    "Could not locate unique rendered video"
                )

            rendered_path = candidates[0]

            initial_probe = probe_video(
                rendered_path
            )

            # Correct small frame-rounding differences.
            frame_difference = (
                target_frames
                - initial_probe["totalFrames"]
            )

            if abs(frame_difference) > fps:
                raise RuntimeError(
                    "Unexpected Manim frame count difference"
                )

            if frame_difference != 0:

                padding = (
                    max(0, frame_difference) / fps
                )

                correction_command = [
                    "ffmpeg",
                    "-y",
                    "-v", "error",
                    "-i", str(rendered_path),
                    "-vf",
                    f"tpad=stop_mode=clone:stop_duration={padding}",
                    "-frames:v", str(target_frames),
                    "-c:v", "libx264",
                    "-crf", "18",
                    "-pix_fmt", "yuv420p",
                    "-an",
                    str(temporary_output)
                ]

                subprocess.run(
                    correction_command,
                    check=True,
                    capture_output=True,
                    timeout=300
                )

            else:
                shutil.copyfile(
                    rendered_path,
                    temporary_output
                )

            metadata = probe_video(
                temporary_output
            )

            if (
                metadata["width"] != width
                or metadata["height"] != height
                or metadata["fps"] != fps
                or metadata["totalFrames"] != target_frames
                or metadata["codec"] != "h264"
                or metadata["size"] <= 0
            ):
                raise RuntimeError(
                    "Final video verification failed"
                )

            if abs(
                metadata["duration"] - target_frames / fps
            ) > 1 / fps:
                raise RuntimeError(
                    "Final video duration mismatch"
                )

            if (
                metadata["duration"] + 0.001
                < scene["audioDurationSeconds"]
            ):
                raise RuntimeError(
                    "Final video is shorter than narration"
                )

            os.replace(
                temporary_output,
                final_path
            )

            render_time = round(
                time.perf_counter() - started,
                3
            )

            logger.info(
                "Completed %s in %.3f seconds",
                scene_id,
                render_time
            )

            return {
                "success": True,
                "productionId": production_id,
                "sceneId": scene_id,
                "renderer": "manim",
                "template": template,
                "videoFile": final_path.name,
                "videoPath": str(final_path),
                "relativeVideoPath": (
                    f"{production_id}/video/{scene_id}.mp4"
                ),
                "videoSizeBytes": metadata["size"],
                "videoDurationSeconds": (
                    metadata["totalFrames"] / metadata["fps"]
                ),
                "probedDurationSeconds": metadata["duration"],
                "totalFrames": metadata["totalFrames"],
                "fps": metadata["fps"],
                "width": metadata["width"],
                "height": metadata["height"],
                "renderTimeSeconds": render_time,
                "frameCorrection": frame_difference,
                "ffprobeVerified": True,
                "renderStatus": "RENDERED"
            }

    finally:

        temporary_output.unlink(
            missing_ok=True
        )


@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "service": "video-manim-service",
        "engine": "manim",
        "renderer": "cairo",
        "templates": list(TEMPLATES.keys()),
        "rendering": render_lock.locked(),
        "maxConcurrentRenders": 1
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
            detail="Manim renderer is busy"
        )

    async with render_lock:

        try:
            return await asyncio.to_thread(
                render_scene,
                scene,
                template
            )

        except Exception as error:

            logger.exception("Rendering failed")

            raise HTTPException(
                status_code=500,
                detail="Rendering failed. Check container logs."
            ) from error

# Professional transparent asset API

from asset_processor import (
    process_asset,
    validate_asset,
    ASSET_TEMPLATES
)


@app.get("/asset-templates")
async def asset_templates():

    return {
        "status": "healthy",
        "engine": "manim",
        "apiVersion": "1.1.0",
        "templates": list(ASSET_TEMPLATES.keys()),
        "transparent": True,
        "outputCodec": "vp9",
        "outputFormat": "webm",
        "maxConcurrentRenders": 1,
        "rendering": render_lock.locked()
    }


@app.post("/render-asset")
async def render_asset(data: dict):

    try:

        validate_asset(
            data,
            validate_latex
        )

    except (ValueError, TypeError, AttributeError) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    if render_lock.locked():

        raise HTTPException(
            status_code=429,
            detail="Manim renderer is busy"
        )

    async with render_lock:

        task = asyncio.create_task(
            asyncio.to_thread(
                process_asset,
                data,
                validate_latex
            )
        )

        try:

            return await asyncio.shield(task)

        except asyncio.CancelledError:

            # Keep the rendering lock until processing ends.
            try:
                await task
            except Exception:
                logger.exception(
                    "Asset processing failed after cancellation"
                )

            raise

        except FileExistsError as error:

            raise HTTPException(
                status_code=409,
                detail="Asset already exists"
            ) from error

        except Exception as error:

            logger.exception(
                "Manim asset processing failed"
            )

            raise HTTPException(
                status_code=500,
                detail=(
                    "Asset processing failed. "
                    "Check container logs."
                )
            ) from error