
import bpy
import math
from mathutils import Vector


def validate_frames(start_frame, end_frame):
    if start_frame < 1 or end_frame <= start_frame:
        raise ValueError("Invalid animation frame range")


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def animate_translation(
    obj,
    start_position,
    end_position,
    start_frame=1,
    end_frame=72,
):
    validate_frames(start_frame, end_frame)

    start = Vector(start_position)
    end = Vector(end_position)

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        obj.location = start.lerp(
            end,
            smoothstep(t),
        )

        obj.keyframe_insert(
            data_path="location",
            frame=frame,
        )


def animate_explode(
    obj,
    offset=(0, 0, 0.3),
    start_frame=1,
    end_frame=36,
    original_position=None,
):
    if original_position is None:
        original_position = obj.location.copy()

    original = Vector(original_position)
    exploded = original + Vector(offset)

    animate_translation(
        obj,
        original,
        exploded,
        start_frame,
        end_frame,
    )

    return original


def animate_reassemble(
    obj,
    original_position,
    start_frame=37,
    end_frame=72,
):
    bpy.context.scene.frame_set(start_frame)

    current = obj.location.copy()

    animate_translation(
        obj,
        current,
        original_position,
        start_frame,
        end_frame,
    )


def animate_rotation(
    obj,
    axis="Z",
    start_degrees=0,
    end_degrees=360,
    start_frame=1,
    end_frame=72,
    constant_speed=True,
):
    validate_frames(start_frame, end_frame)

    axes = {"X": 0, "Y": 1, "Z": 2}

    if axis not in axes:
        raise ValueError("Invalid rotation axis")

    index = axes[axis]

    obj.rotation_mode = "XYZ"

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        if not constant_speed:
            t = smoothstep(t)

        degrees = (
            start_degrees
            + (end_degrees - start_degrees) * t
        )

        obj.rotation_euler[index] = (
            math.radians(degrees)
        )

        obj.keyframe_insert(
            data_path="rotation_euler",
            index=index,
            frame=frame,
        )


def animate_scale(
    obj,
    start_scale=(1, 1, 1),
    end_scale=(1.1, 1.1, 1.1),
    start_frame=1,
    end_frame=24,
):
    validate_frames(start_frame, end_frame)

    start = Vector(start_scale)
    end = Vector(end_scale)

    if min(start) <= 0 or min(end) <= 0:
        raise ValueError("Scale must be positive")

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        obj.scale = start.lerp(
            end,
            smoothstep(t),
        )

        obj.keyframe_insert(
            data_path="scale",
            frame=frame,
        )


def animate_visibility(obj, visible, frame):
    if frame < 1:
        raise ValueError("Invalid frame")

    obj.hide_render = not visible

    obj.keyframe_insert(
        data_path="hide_render",
        frame=frame,
    )


def animate_highlight(
    obj,
    color=(1.0, 0.65, 0.015, 1.0),
    strength=0.5,
    start_frame=1,
    peak_frame=12,
    end_frame=24,
):
    if not start_frame < peak_frame < end_frame:
        raise ValueError("Invalid highlight timing")

    if strength < 0:
        raise ValueError("Invalid emission strength")

    if obj.type != "MESH":
        raise TypeError("Highlight requires a mesh")

    if obj.active_material is None:
        raise ValueError("Object requires a material")

    if not obj.active_material.use_nodes:
        raise ValueError("Material requires nodes")

    # Copy the material so highlighting this object
    # does not affect other objects using the preset.
    material = obj.active_material.copy()
    material.name = obj.name + "_Highlight"

    obj.active_material = material

    bsdf = material.node_tree.nodes.get(
        "Principled BSDF"
    )

    if bsdf is None:
        raise ValueError("Principled BSDF not found")

    emission_color = bsdf.inputs["Emission Color"]
    emission_strength = bsdf.inputs["Emission Strength"]

    original_color = tuple(
        emission_color.default_value
    )

    original_strength = (
        emission_strength.default_value
    )

    for frame, value, tint in [
        (start_frame, original_strength, original_color),
        (peak_frame, strength, color),
        (end_frame, original_strength, original_color),
    ]:
        emission_color.default_value = tint
        emission_strength.default_value = value

        emission_color.keyframe_insert(
            data_path="default_value",
            frame=frame,
        )

        emission_strength.keyframe_insert(
            data_path="default_value",
            frame=frame,
        )

    return material
