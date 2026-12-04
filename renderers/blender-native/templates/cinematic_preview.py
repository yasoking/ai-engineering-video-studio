
import bpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "utils"))
sys.path.insert(0, str(ROOT / "materials"))

from advanced_materials import assign_advanced_material
from background import setup_background
from render import render_preview, save_project

OUT = (
    Path(__file__).resolve().parents[3].parent
    / "ai-video-studio"
    / "output"
    / "professional-benchmark"
)

source = OUT / "wing_professional.blend"

if not source.is_file():
    raise FileNotFoundError(source)

bpy.ops.wm.open_mainfile(filepath=str(source))

scene = bpy.context.scene
scene.frame_set(80)

# Replace the basic materials.
for obj in list(scene.objects):

    if obj.name in ("Upper_skin", "Lower_skin"):
        assign_advanced_material(
            obj, "anodized_blue"
        )

    elif obj.name.startswith("Rib_"):
        assign_advanced_material(
            obj, "brushed_aluminum"
        )

    elif obj.name in ("Main_spar", "Rear_spar"):
        assign_advanced_material(
            obj, "brass_alloy"
        )

# Remove the old illuminated floor from rendering.
floor = bpy.data.objects.get("Studio_floor")

if floor is not None:
    floor.hide_render = True

# Apply cinematic background.
setup_background("cinematic_dark")

# High-quality preview settings.
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100

scene.eevee.taa_render_samples = 32

scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"

print(
    "CINEMATIC_PREVIEW:",
    render_preview(
        OUT / "wing_cinematic.png",
        frame=80
    ),
    flush=True
)

print(
    "PROJECT:",
    save_project(
        OUT / "wing_cinematic.blend"
    ),
    flush=True
)


