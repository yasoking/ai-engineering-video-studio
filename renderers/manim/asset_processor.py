import json
import math
import os
import re
import subprocess
import tempfile
import time
import logging

from pathlib import Path
from fractions import Fraction
from uuid import uuid4
from graph_validator import validate_graph

logger = logging.getLogger("manim-assets")

OUTPUT_ROOT = Path("/output")
APP_ROOT = Path("/app")

SUPPORTED_RESOLUTIONS = {
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920)
}

SUPPORTED_FPS = {24, 25, 30, 60}

ALLOWED_COLORS = {
    "white", "blue", "green",
    "orange", "yellow", "red"
}

ASSET_TEMPLATES = {
    "equation": {
        "file": APP_ROOT / "templates" / "equation_asset.py",
        "class": "EquationAsset"
    },
    "graph": {
        "file": APP_ROOT / "templates" / "graph_asset.py",
        "class": "GraphAsset"
    }
}

def validate_asset(data, validate_latex):

    if not isinstance(data, dict):
        raise ValueError("Invalid asset request")

    identifiers = {
        "productionId": r"video-[0-9]{1,20}",
        "sceneId": r"S[0-9]{3,12}",
        "assetId": r"[A-Za-z0-9_-]{1,64}"
    }

    for field, pattern in identifiers.items():

        value = data.get(field)

        if (
            not isinstance(value, str)
            or not re.fullmatch(pattern, value)
        ):
            raise ValueError(f"Invalid {field}")

    if (
        not isinstance(data.get("template"), str)
        or data["template"] not in ASSET_TEMPLATES
    ):
        raise ValueError("Unsupported asset template")

    if data.get("language") not in ("ar", "en"):
        raise ValueError("Unsupported language")

    if data.get("transparent") is not True:
        raise ValueError("Transparency must be enabled")

    resolution = data.get("resolution")
    animation = data.get("animation")

    if not isinstance(resolution, dict):
        raise ValueError("Invalid resolution")

    if not isinstance(animation, dict):
        raise ValueError("Invalid animation")

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    if any(
        type(v) is not int
        for v in (width, height, fps)
    ):
        raise ValueError("Invalid resolution values")

    if (width, height) not in SUPPORTED_RESOLUTIONS:
        raise ValueError("Unsupported resolution")

    if fps not in SUPPORTED_FPS:
        raise ValueError("Unsupported FPS")

    duration = animation.get("durationSeconds")

    if (
        type(duration) not in (int, float)
        or not 1 <= duration <= 60
        or not math.isfinite(duration)
    ):
        raise ValueError("Duration must be 1 to 60 seconds")

    frames = math.ceil(duration * fps)
    if data["template"] == "graph":

        validate_graph(data)

        return width, height, fps, frames
    equations = data.get("equations")

    if (
        not isinstance(equations, list)
        or not 1 <= len(equations) <= 10
    ):
        raise ValueError("Provide 1 to 10 equations")

    if frames // len(equations) < 4:
        raise ValueError("Insufficient animation frames")

    for equation in equations:

        if not isinstance(equation, dict):
            raise ValueError("Invalid equation object")

        validate_latex(equation.get("latex"))

        if equation.get("color", "white") not in ALLOWED_COLORS:
            raise ValueError("Invalid equation color")

        font_size = equation.get("fontSize", 90)

        if (
            type(font_size) is not int
            or not 20 <= font_size <= 160
        ):
            raise ValueError("Invalid font size")

        if equation.get("transition", "transform") not in (
            "write", "transform", "fade"
        ):
            raise ValueError("Invalid transition")

        explanation = equation.get("explanation", "")

        if (
            not isinstance(explanation, str)
            or len(explanation) > 300
        ):
            raise ValueError("Invalid explanation")

        highlights = equation.get("highlights", [])

        if (
            not isinstance(highlights, list)
            or len(highlights) > 10
        ):
            raise ValueError("Invalid highlights")

        for highlight in highlights:

            if not isinstance(highlight, dict):
                raise ValueError("Invalid highlight")

            tex = highlight.get("tex")

            if (
                not isinstance(tex, str)
                or not tex.strip()
                or len(tex) > 100
                or tex not in equation["latex"]
            ):
                raise ValueError("Invalid highlight text")

            if highlight.get("color") not in ALLOWED_COLORS:
                raise ValueError("Invalid highlight color")

    return width, height, fps, frames


def run_command(command, timeout, env=None, cwd=None):

    result = subprocess.run(
        command,
        env=env,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout
    )

    if result.returncode != 0:

        logger.error(result.stderr[-8000:])

        raise RuntimeError(
            f"{command[0]} failed. Check container logs."
        )

    return result.stdout


def probe_media(file_path):

    output = run_command(
        [
            "ffprobe",
            "-v", "error",
            "-count_frames",
            "-show_streams",
            "-show_format",
            "-of", "json",
            str(file_path)
        ],
        timeout=300
    )

    return json.loads(output)


def verify_asset(file_path, width, height, fps, frames):

    metadata = probe_media(file_path)

    streams = metadata.get("streams", [])

    videos = [
        s for s in streams
        if s.get("codec_type") == "video"
    ]

    if len(videos) != 1:
        raise RuntimeError("Invalid video stream count")

    if any(
        s.get("codec_type") == "audio"
        for s in streams
    ):
        raise RuntimeError("Asset must not contain audio")

    stream = videos[0]

    duration = float(metadata["format"]["duration"])

    checks = {
        "codec": stream["codec_name"] == "vp9",
        "width": stream["width"] == width,
        "height": stream["height"] == height,
        "fps": Fraction(stream["r_frame_rate"]) == fps,
        "frames": int(stream["nb_read_frames"]) == frames,
        "alpha": stream.get("tags", {}).get("alpha_mode") == "1",
        "duration": (
            math.isfinite(duration)
            and abs(duration - frames / fps) <= 1 / fps
        ),
        "size": file_path.stat().st_size > 0
    }

    failed = [
        name for name, passed in checks.items()
        if not passed
    ]

    if failed:
        raise RuntimeError(
            "Asset verification failed: " + ", ".join(failed)
        )

    run_command(
        [
            "ffmpeg",
            "-v", "error",
            "-xerror",
            "-c:v", "libvpx-vp9",
            "-i", str(file_path),
            "-vf", "alphaextract",
            "-f", "null", "-"
        ],
        timeout=600
    )

    return {
        "duration": duration,
        "size": file_path.stat().st_size
    }


def process_asset(data, validate_latex):

    started = time.perf_counter()

    width, height, fps, frames = validate_asset(
        data, validate_latex
    )

    production_id = data["productionId"]
    scene_id = data["sceneId"]
    asset_id = data["assetId"]

    template = ASSET_TEMPLATES[data["template"]]

    relative_path = (
        f"professional-assets/{production_id}/"
        f"{scene_id}/{asset_id}.webm"
    )

    final_path = OUTPUT_ROOT / relative_path

    final_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if final_path.exists():
        raise FileExistsError("Asset already exists")

    temporary_output = final_path.parent / (
        f"{asset_id}-{uuid4().hex}.tmp.webm"
    )

    try:

        with tempfile.TemporaryDirectory(
            prefix="manim-asset-"
        ) as temporary_directory:

            work_dir = Path(temporary_directory)

            input_path = work_dir / "asset.json"
            media_dir = work_dir / "media"

            input_path.write_text(
                json.dumps(
                    data,
                    ensure_ascii=False,
                    allow_nan=False
                ),
                encoding="utf-8"
            )

            environment = os.environ.copy()

            environment["MANIM_ASSET_INPUT"] = str(
                input_path
            )

            render_started = time.perf_counter()

            run_command(
                [
                    "manim", "render",
                    "--renderer", "cairo",
                    "--transparent",
                    "--format", "mov",
                    "--resolution", f"{width},{height}",
                    "--fps", str(fps),
                    "--media_dir", str(media_dir),
                    "--output_file", "rendered_asset.mov",
                    "--disable_caching",
                    str(template["file"]),
                    template["class"]
                ],
                timeout=900,
                env=environment,
                cwd=str(work_dir)
            )

            render_seconds = (
                time.perf_counter() - render_started
            )

            candidates = list(
                media_dir.rglob("rendered_asset.mov")
            )

            if len(candidates) != 1:
                raise RuntimeError(
                    "Could not locate unique Manim output"
                )

            intermediate = candidates[0]

            initial = probe_media(intermediate)

            stream = next(
                s for s in initial["streams"]
                if s.get("codec_type") == "video"
            )

            if stream.get("pix_fmt") != "argb":
                raise RuntimeError(
                    "Intermediate alpha format is invalid"
                )

            initial_frames = int(
                stream["nb_read_frames"]
            )

            frame_difference = frames - initial_frames

            # Bounded, template-aware frame correction.
            if data["template"] == "equation":
                equation_count = len(data["equations"])

                if not 1 <= equation_count <= 10:
                    raise RuntimeError(
                        "Invalid equation count"
                    )

                max_frame_correction = min(
                    20,
                    max(2, equation_count * 2)
                )

            elif data["template"] == "graph":
                max_frame_correction = 2

            else:
                max_frame_correction = 2

            if initial_frames <= 0:
                raise RuntimeError(
                    "Intermediate video contains no frames"
                )

            if abs(frame_difference) > max_frame_correction:
                raise RuntimeError(
                    f"Frame mismatch exceeds correction limit: "
                    f"expected {frames}, received {initial_frames}"
                )

            frame_filters = [
                "format=yuva420p"
            ]

            if frame_difference > 0:
                frame_filters.append(
                    f"tpad=stop_mode=clone:stop={frame_difference}"
                )

            frame_filters.extend([
                f"trim=end_frame={frames}",
                f"setpts=N/({fps}*TB)"
            ])

            normalization_filter = ",".join(frame_filters)

            if frame_difference != 0:
                logger.warning(
                    "Normalizing Manim asset %s: "
                    "expected=%d, actual=%d, correction=%d",
                    asset_id,
                    frames,
                    initial_frames,
                    frame_difference
                )

            encoding_started = time.perf_counter()

            run_command(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-v", "error",
                    "-y",
                    "-i", str(intermediate),
                    "-vf", normalization_filter,
                    "-frames:v", str(frames),
                    "-c:v", "libvpx-vp9",
                    "-pix_fmt", "yuva420p",
                    "-b:v", "0",
                    "-crf", "18",
                    "-auto-alt-ref", "0",
                    "-deadline", "good",
                    "-cpu-used", "4",
                    "-an",
                    str(temporary_output)
                ],
                timeout=600
            )

            encoding_seconds = (
                time.perf_counter() - encoding_started
            )

            verified = verify_asset(
                temporary_output,
                width, height, fps, frames
            )

            os.replace(
                temporary_output,
                final_path
            )

            return {
                "success": True,
                "productionId": production_id,
                "sceneId": scene_id,
                "assetId": asset_id,
                "template": data["template"],
                "engine": "manim",
                "renderer": "cairo",
                "codec": "vp9",
                "transparent": True,
                "width": width,
                "height": height,
                "fps": fps,
                "totalFrames": frames,
                "durationSeconds": frames / fps,
                "frameNormalization": {
                    "originalFrames": initial_frames,
                    "expectedFrames": frames,
                    "correctedFrames": frame_difference,
                    "applied": frame_difference != 0,
                    "method": (
                        "trim"
                        if frame_difference < 0
                        else "extend"
                        if frame_difference > 0
                        else "none"
                    )
                },
                "assetSizeBytes": verified["size"],
                "assetPath": str(final_path),
                "relativeAssetPath": relative_path,
                "ffprobeVerified": True,
                "alphaDecodeVerified": True,
                "renderSeconds": round(render_seconds, 3),
                "encodingSeconds": round(encoding_seconds, 3),
                "totalProcessingSeconds": round(
                    time.perf_counter() - started, 3
                ),
                "status": "COMPLETED"
            }

    finally:

        temporary_output.unlink(missing_ok=True)