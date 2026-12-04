
import bpy
import math
from mathutils import Vector


FORCE_COLORS = {
    "lift": (0.0, 0.65, 1.0, 1.0),
    "drag": (1.0, 0.65, 0.01, 1.0),
    "thrust": (0.02, 0.8, 0.15, 1.0),
    "weight": (1.0, 0.025, 0.025, 1.0),
    "tension": (0.0, 0.65, 1.0, 1.0),
    "compression": (1.0, 0.65, 0.01, 1.0),
    "velocity": (0.025, 0.2, 1.0, 1.0),
    "reference": (0.85, 0.9, 1.0, 1.0),
}


def create_emission_material(
    name,
    color,
    strength=2.5,
):
    if strength < 0:
        raise ValueError("Invalid emission strength")

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new(
        "ShaderNodeOutputMaterial"
    )

    emission = nodes.new(
        "ShaderNodeEmission"
    )

    emission.inputs["Color"].default_value = color

    emission.inputs["Strength"].default_value = (
        strength
    )

    links.new(
        emission.outputs["Emission"],
        output.inputs["Surface"],
    )

    return mat


def create_force_arrow(
    name,
    origin=(0, 0, 0),
    direction=(0, 0, 1),
    length=0.5,
    radius=0.012,
    head_ratio=0.22,
    force_type="lift",
    strength=2.5,
):
    if length <= 0 or radius <= 0:
        raise ValueError("Invalid arrow dimensions")

    if not 0.1 <= head_ratio <= 0.5:
        raise ValueError("Invalid arrow head ratio")

    if force_type not in FORCE_COLORS:
        raise ValueError("Unknown force type")

    direction = Vector(direction)

    if direction.length < 0.000001:
        raise ValueError("Zero direction vector")

    direction.normalize()

    head_length = length * head_ratio
    shaft_length = length - head_length

    mat = create_emission_material(
        name + "_Material",
        FORCE_COLORS[force_type],
        strength,
    )

    root = bpy.data.objects.new(name, None)

    bpy.context.scene.collection.objects.link(root)

    root.location = origin
    root.rotation_mode = "QUATERNION"

    root.rotation_quaternion = (
        direction.to_track_quat("Z", "Y")
    )

    # Arrow shaft
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=radius,
        depth=shaft_length,
    )

    shaft = bpy.context.object
    shaft.name = name + "_Shaft"
    shaft.parent = root
    shaft.location = (0, 0, shaft_length / 2)
    shaft.data.materials.append(mat)

    # Arrow head
    bpy.ops.mesh.primitive_cone_add(
        vertices=32,
        radius1=radius * 2.5,
        radius2=0,
        depth=head_length,
    )

    head = bpy.context.object
    head.name = name + "_Head"
    head.parent = root

    head.location = (
        0,
        0,
        shaft_length + head_length / 2,
    )

    head.data.materials.append(mat)

    for obj in (shaft, head):
        for polygon in obj.data.polygons:
            polygon.use_smooth = (
                len(polygon.vertices) <= 4
            )

    root["force_type"] = force_type
    root["display_length"] = length

    return root


def animate_arrow_growth(
    arrow,
    start_frame=1,
    end_frame=24,
):
    if start_frame < 1 or end_frame <= start_frame:
        raise ValueError("Invalid animation range")

    for frame in range(start_frame, end_frame + 1):

        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        t = t * t * (3 - 2 * t)

        arrow.scale = (
            1.0,
            1.0,
            max(0.001, t),
        )

        arrow.keyframe_insert(
            data_path="scale",
            frame=frame,
        )


def animate_arrow_visibility(
    arrow,
    visible,
    frame,
):
    if frame < 1:
        raise ValueError("Invalid frame")

    for obj in arrow.children_recursive:
        obj.hide_render = not visible

        obj.keyframe_insert(
            data_path="hide_render",
            frame=frame,
        )


def create_distributed_load(
    name,
    start,
    end,
    direction=(0, 0, -1),
    count=10,
    length=0.25,
    radius=0.008,
    force_type="compression",
    distribution="uniform",
):
    if not isinstance(count, int) or not 2 <= count <= 100:
        raise ValueError("Invalid arrow count")

    if distribution not in (
        "uniform",
        "elliptical",
        "triangular",
    ):
        raise ValueError("Unknown distribution")

    start = Vector(start)
    end = Vector(end)

    arrows = []

    for i in range(count):

        t = i / (count - 1)

        origin = start.lerp(end, t)

        factor = 1.0

        if distribution == "elliptical":
            factor = math.sqrt(
                max(0, 1 - (2 * t - 1) ** 2)
            )

        elif distribution == "triangular":
            factor = 1 - t

        if factor < 0.01:
            continue

        arrow = create_force_arrow(
            name=f"{name}_{i:03d}",
            origin=origin,
            direction=direction,
            length=length * factor,
            radius=radius,
            force_type=force_type,
        )

        arrows.append(arrow)

    return arrows
