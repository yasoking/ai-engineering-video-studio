
import bpy
from pathlib import Path


BACKGROUND_OBJECTS = {
    "Studio_floor",
    "CinematicBackground",
}


def configure_transparency(scene=None):
    scene = scene or bpy.context.scene

    hidden_objects = []

    for obj in scene.objects:
        if obj.name in BACKGROUND_OBJECTS:
            obj.hide_render = True
            hidden_objects.append(obj.name)

    scene.render.film_transparent = True

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15

    return {
        "transparent": scene.render.film_transparent,
        "format": scene.render.image_settings.file_format,
        "colorMode": scene.render.image_settings.color_mode,
        "hiddenObjects": hidden_objects,
    }


def render_transparent_preview(output_path, frame=None):
    scene = bpy.context.scene

    settings = configure_transparency(scene)

    output_path = Path(output_path)
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if frame is not None:
        scene.frame_set(frame)

    scene.render.filepath = str(output_path)

    bpy.ops.render.render(write_still=True)

    if not output_path.is_file():
        raise RuntimeError("Transparent render was not created.")

    return {
        "success": True,
        "file": str(output_path),
        "frame": scene.frame_current,
        "sizeBytes": output_path.stat().st_size,
        **settings,
    }
