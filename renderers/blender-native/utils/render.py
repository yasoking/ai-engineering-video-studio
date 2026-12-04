
import bpy
import time
from pathlib import Path


QUALITY_PROFILES = {
    "draft": {
        "width": 1280,
        "height": 720,
        "fps": 12,
        "samples": 8,
    },
    "standard": {
        "width": 1280,
        "height": 720,
        "fps": 24,
        "samples": 16,
    },
    "professional": {
        "width": 1920,
        "height": 1080,
        "fps": 24,
        "samples": 32,
    },
    "premium": {
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "samples": 64,
    },
}


def configure_render(
    profile="standard",
    transparent=False,
    total_frames=72,
    width=None,
    height=None,
    fps=None,
    samples=None,
):
    if profile not in QUALITY_PROFILES:
        raise ValueError(
            f"Unknown quality profile: {profile}"
        )

    settings = QUALITY_PROFILES[profile].copy()

    overrides = {
        "width": width,
        "height": height,
        "fps": fps,
        "samples": samples,
    }

    for key, value in overrides.items():
        if value is not None:
            settings[key] = value

    if (settings["width"], settings["height"]) not in (
        (1280, 720),
        (1920, 1080),
        (720, 1280),
        (1080, 1920),
    ):
        raise ValueError("Unsupported resolution")

    if settings["fps"] not in (12, 24, 25, 30, 60):
        raise ValueError("Unsupported frame rate")

    if not 1 <= settings["samples"] <= 128:
        raise ValueError("Invalid sample count")

    if not isinstance(total_frames, int):
        raise ValueError("Frame count must be integer")

    if not 1 <= total_frames <= 18000:
        raise ValueError("Invalid frame count")

    scene = bpy.context.scene

    scene.render.engine = "BLENDER_EEVEE_NEXT"

    scene.render.resolution_x = settings["width"]
    scene.render.resolution_y = settings["height"]
    scene.render.resolution_percentage = 100

    scene.render.fps = settings["fps"]
    scene.render.fps_base = 1.0

    scene.eevee.taa_render_samples = (
        settings["samples"]
    )

    scene.eevee.use_raytracing = False

    scene.render.film_transparent = transparent

    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.frame_step = 1

    scene.render.image_settings.file_format = "PNG"

    scene.render.image_settings.color_mode = (
        "RGBA" if transparent else "RGB"
    )

    scene.render.image_settings.color_depth = "8"

    scene.render.use_file_extension = True

    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    scene.frame_set(1)

    return settings


def render_preview(output_path, frame=1):

    scene = bpy.context.scene

    if not scene.frame_start <= frame <= scene.frame_end:
        raise ValueError("Frame outside scene range")

    if scene.camera is None:
        raise RuntimeError("No active camera")

    output = Path(output_path).resolve()

    if output.suffix.lower() != ".png":
        raise ValueError("Preview must be a PNG file")

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    scene.frame_set(frame)
    scene.render.filepath = str(output)

    start = time.perf_counter()

    bpy.ops.render.render(write_still=True)

    elapsed = time.perf_counter() - start

    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Preview rendering failed")

    return {
        "success": True,
        "file": str(output),
        "frame": frame,
        "renderSeconds": round(elapsed, 3),
        "sizeBytes": output.stat().st_size,
    }


def render_sequence(output_directory):

    scene = bpy.context.scene

    if scene.camera is None:
        raise RuntimeError("No active camera")

    directory = Path(output_directory).resolve()

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    if any(directory.glob("frame_*.png")):
        raise RuntimeError(
            "Output directory contains previous frames"
        )

    scene.render.image_settings.file_format = "PNG"

    scene.render.filepath = str(
        directory / "frame_"
    )

    start = time.perf_counter()

    bpy.ops.render.render(animation=True)

    elapsed = time.perf_counter() - start

    expected = (
        scene.frame_end - scene.frame_start + 1
    )

    files = sorted(
        directory.glob("frame_*.png")
    )

    if len(files) != expected:
        raise RuntimeError(
            f"Expected {expected} frames, "
            f"found {len(files)}"
        )

    if any(f.stat().st_size == 0 for f in files):
        raise RuntimeError("Empty rendered frame")

    return {
        "success": True,
        "directory": str(directory),
        "totalFrames": len(files),
        "fps": scene.render.fps,
        "durationSeconds": round(
            len(files) / scene.render.fps, 3
        ),
        "renderSeconds": round(elapsed, 3),
        "averageSecondsPerFrame": round(
            elapsed / len(files), 3
        ),
    }


def save_project(output_path):

    output = Path(output_path).resolve()

    if output.suffix.lower() != ".blend":
        raise ValueError("Expected a .blend file")

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    bpy.ops.wm.save_as_mainfile(
        filepath=str(output)
    )

    return str(output)

