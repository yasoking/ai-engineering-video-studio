
import json
import math
import re
import subprocess
import time
import uuid
import os
from pathlib import Path
from fractions import Fraction


# ==========================================
# 1. CONFIGURATION
# ==========================================

SERVICE_ROOT = Path(__file__).resolve().parent
NATIVE_ROOT = SERVICE_ROOT.parent
STUDIO_ROOT = NATIVE_ROOT.parents[1]

OUTPUT_ROOT = STUDIO_ROOT / "output"

STATE_ROOT = SERVICE_ROOT / "state"
LOG_ROOT = SERVICE_ROOT / "logs"

BLENDER_PATH = Path(
    os.environ.get(
        "BLENDER_EXECUTABLE",
        r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
    )
)

ENCODER_CONTAINER = os.environ.get(
    "VIDEO_ENCODER_CONTAINER",
    "video-remotion-service",
)

TEMPLATES = {
    "wing": NATIVE_ROOT
    / "templates"
    / "wing_production.py"
}

TEMPLATES["universal"] = NATIVE_ROOT / "templates" / "universal_production.py"

STATE_ROOT.mkdir(parents=True, exist_ok=True)
LOG_ROOT.mkdir(parents=True, exist_ok=True)


# ==========================================
# 2. INPUT VALIDATION
# ==========================================

def validate_job(job):

    if not isinstance(job, dict):
        raise ValueError("Job must be a JSON object")

    identifiers = {
        "productionId": r"video-[0-9]{1,20}",
        "sceneId": r"S[0-9]{3,12}",
        "assetId": r"[A-Za-z0-9_-]{1,64}",
    }

    for key, pattern in identifiers.items():

        value = job.get(key)

        if (
            not isinstance(value, str)
            or not re.fullmatch(pattern, value)
        ):
            raise ValueError(f"Invalid {key}")

    template = job.get("template")

    if (
        not isinstance(template, str)
        or template not in TEMPLATES
    ):
        raise ValueError("Unsupported template")

    if job.get("quality", "standard") not in (
        "draft",
        "standard",
        "professional",
        "premium",
    ):
        raise ValueError("Invalid quality profile")

    if job.get("transparent") is not True:
        raise ValueError(
            "This processor requires transparent assets"
        )

    resolution = job.get("resolution")
    animation = job.get("animation")
    geometry = job.get("geometry")

    if not all(
        isinstance(value, dict)
        for value in (resolution, animation, geometry)
    ):
        raise ValueError("Invalid job configuration")

    width = resolution.get("width")
    height = resolution.get("height")
    fps = resolution.get("fps")

    if any(
        type(value) is not int
        for value in (width, height, fps)
    ):
        raise ValueError("Invalid resolution or FPS")

    if (width, height) not in (
        (1280, 720),
        (1920, 1080),
        (720, 1280),
        (1080, 1920),
    ):
        raise ValueError("Unsupported resolution")

    if fps not in (12, 24, 25, 30, 60):
        raise ValueError("Unsupported FPS")

    duration = animation.get("durationSeconds")

    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or not 1 <= duration <= 60
    ):
        raise ValueError("Invalid animation duration")

    if animation.get("type") not in (
        "static", "orbit", "exploded", "assembly"
    ):
        raise ValueError("Unsupported animation")

    return {
        "width": width,
        "height": height,
        "fps": fps,
        "totalFrames": math.ceil(duration * fps),
    }


# ==========================================
# 3. SUBPROCESS EXECUTION
# ==========================================

def run_command(command, log_path, timeout):

    with log_path.open(
        "a", encoding="utf-8"
    ) as log:

        result = subprocess.run(
            [str(value) for value in command],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            shell=False,
        )

    if result.returncode != 0:
        raise RuntimeError(
            f"Process failed with exit code "
            f"{result.returncode}. "
            f"See {log_path.name}"
        )


def docker_command(arguments):

    return [
        "docker",
        "exec",
        ENCODER_CONTAINER,
        *arguments,
    ]


def probe_media(container_path):

    result = subprocess.run(
        docker_command([
            "ffprobe",
            "-v", "error",
            "-count_frames",
            "-show_streams",
            "-show_format",
            "-of", "json",
            container_path,
        ]),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
        check=True,
        shell=False,
    )

    return json.loads(result.stdout)


# ==========================================
# 4. RENDERING AND ENCODING
# ==========================================

def process_job(job, progress=None):

    def update(status):

        if progress is not None:
            progress(status)

        print("JOB_STATUS:", status, flush=True)

    started = time.monotonic()

    update("VALIDATING")

    expected = validate_job(job)

    production_id = job["productionId"]
    scene_id = job["sceneId"]
    asset_id = job["assetId"]

    job_id = uuid.uuid4().hex

    job_file = STATE_ROOT / f"{job_id}.json"
    log_file = LOG_ROOT / f"{job_id}.log"

    native_relative = (
        f"native-assets/{production_id}/"
        f"{scene_id}/{asset_id}"
    )

    native_output = OUTPUT_ROOT / native_relative

    asset_relative = (
        f"professional-assets/{production_id}/"
        f"{scene_id}/{asset_id}.webm"
    )

    asset_output = OUTPUT_ROOT / asset_relative

    if native_output.exists() or asset_output.exists():
        raise FileExistsError(
            "Asset already exists. Use a new asset ID."
        )

    asset_output.parent.mkdir(
        parents=True, exist_ok=True
    )

    temporary_output = asset_output.with_name(
        f"{asset_id}.{job_id}.tmp.webm"
    )

    temporary_relative = (
        temporary_output
        .relative_to(OUTPUT_ROOT)
        .as_posix()
    )

    temporary_container = (
        f"/output/{temporary_relative}"
    )

    job_file.write_text(
        json.dumps(job, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    try:

        # ----------------------------------
        # Blender rendering
        # ----------------------------------

        update("RENDERING")

        render_started = time.monotonic()

        run_command(
            [
                BLENDER_PATH,
                "--background",
                "--factory-startup",
                "--python-exit-code", "1",
                "--python",
                TEMPLATES[job["template"]],
                "--",
                job_file,
            ],
            log_file,
            timeout=7200,
        )

        render_seconds = (
            time.monotonic() - render_started
        )

        result_path = native_output / "result.json"

        if not result_path.is_file():
            raise RuntimeError(
                "Blender result.json is missing"
            )

        render_result = json.loads(
            result_path.read_text(encoding="utf-8")
        )

        if render_result.get("success") is not True:
            raise RuntimeError("Blender rendering failed")

        frames = sorted(
            (native_output / "frames")
            .glob("frame_*.png")
        )

        expected_names = [
            f"frame_{i:04d}.png"
            for i in range(
                1, expected["totalFrames"] + 1
            )
        ]

        if [f.name for f in frames] != expected_names:
            raise RuntimeError(
                "Missing or unexpected rendered frames"
            )

        if any(f.stat().st_size <= 0 for f in frames):
            raise RuntimeError("Empty rendered frame")

        for key in (
            "width", "height", "fps", "totalFrames"
        ):
            if render_result.get(key) != expected[key]:
                raise RuntimeError(
                    f"Blender metadata mismatch: {key}"
                )

        # ----------------------------------
        # Transparent WebM encoding
        # ----------------------------------

        update("ENCODING")

        encoding_started = time.monotonic()

        frame_pattern = (
            f"/output/{native_relative}/"
            "frames/frame_%04d.png"
        )

        run_command(
            docker_command([
                "ffmpeg",
                "-hide_banner",
                "-nostdin",
                "-y",
                "-framerate", str(expected["fps"]),
                "-start_number", "1",
                "-i", frame_pattern,
                "-frames:v",
                str(expected["totalFrames"]),
                "-c:v", "libvpx-vp9",
                "-pix_fmt", "yuva420p",
                "-b:v", "0",
                "-crf", "18",
                "-auto-alt-ref", "0",
                "-deadline", "good",
                "-cpu-used", "4",
                "-an",
                temporary_container,
            ]),
            log_file,
            timeout=1800,
        )

        encoding_seconds = (
            time.monotonic() - encoding_started
        )

        # ----------------------------------
        # FFprobe verification
        # ----------------------------------

        update("VERIFYING")

        probe = probe_media(temporary_container)

        streams = probe.get("streams", [])

        videos = [
            stream for stream in streams
            if stream.get("codec_type") == "video"
        ]

        if len(videos) != 1:
            raise RuntimeError(
                "Expected exactly one video stream"
            )

        if any(
            stream.get("codec_type") == "audio"
            for stream in streams
        ):
            raise RuntimeError("Unexpected audio stream")

        video = videos[0]

        if video.get("codec_name") != "vp9":
            raise RuntimeError("Incorrect video codec")

        if video.get("width") != expected["width"]:
            raise RuntimeError("Incorrect video width")

        if video.get("height") != expected["height"]:
            raise RuntimeError("Incorrect video height")

        actual_fps = Fraction(video["r_frame_rate"])

        if actual_fps != expected["fps"]:
            raise RuntimeError("Incorrect video FPS")

        frame_count = int(video["nb_read_frames"])

        if frame_count != expected["totalFrames"]:
            raise RuntimeError("Incorrect frame count")

        tags = {
            key.lower(): str(value)
            for key, value in video.get(
                "tags", {}
            ).items()
        }

        if tags.get("alpha_mode") != "1":
            raise RuntimeError("Missing alpha metadata")

        actual_duration = float(
            probe["format"]["duration"]
        )

        expected_duration = (
            expected["totalFrames"]
            / expected["fps"]
        )

        if (
            not math.isfinite(actual_duration)
            or abs(
                actual_duration - expected_duration
            ) > 1 / expected["fps"]
        ):
            raise RuntimeError("Incorrect video duration")

        # Decode every frame and confirm that
        # its alpha channel can be extracted.

        run_command(
            docker_command([
                "ffmpeg",
                "-v", "error",
                "-xerror",
                "-nostdin",
                "-c:v", "libvpx-vp9",
                "-i", temporary_container,
                "-vf", "alphaextract",
                "-f", "null",
                "-",
            ]),
            log_file,
            timeout=600,
        )

        if not temporary_output.is_file():
            raise RuntimeError("Encoded file missing")

        size = temporary_output.stat().st_size

        if size <= 0:
            raise RuntimeError("Encoded file is empty")

        if asset_output.exists():
            raise FileExistsError(
                "Destination asset already exists"
            )

        temporary_output.rename(asset_output)

        result = {
            "success": True,
            "jobId": job_id,
            "productionId": production_id,
            "sceneId": scene_id,
            "assetId": asset_id,
            "template": job["template"],
            "engine": "blender-native",
            "codec": "vp9",
            "transparent": True,
            "width": expected["width"],
            "height": expected["height"],
            "fps": expected["fps"],
            "totalFrames": frame_count,
            "durationSeconds": actual_duration,
            "assetSizeBytes": size,
            "assetPath": f"/output/{asset_relative}",
            "relativeAssetPath": asset_relative,
            "ffprobeVerified": True,
            "alphaDecodeVerified": True,
            "renderSeconds": round(render_seconds, 3),
            "encodingSeconds": round(
                encoding_seconds, 3
            ),
            "totalProcessingSeconds": round(
                time.monotonic() - started, 3
            ),
            "status": "COMPLETED",
        }

        update("COMPLETED")

        return result

    except Exception:

        update("FAILED")
        raise

    finally:

        temporary_output.unlink(missing_ok=True)
