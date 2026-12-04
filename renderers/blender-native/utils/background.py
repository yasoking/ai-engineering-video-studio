
import bpy
from mathutils import Vector


BACKGROUND_PROFILES = {
    "cinematic_dark": {
        "center": (0.018, 0.030, 0.055, 1),
        "edge": (0.001, 0.002, 0.004, 1),
        "texture": 0.18,
        "strength": 0.8,
    },
    "midnight_blue": {
        "center": (0.015, 0.045, 0.090, 1),
        "edge": (0.001, 0.003, 0.009, 1),
        "texture": 0.12,
        "strength": 0.9,
    },
    "industrial_dark": {
        "center": (0.045, 0.035, 0.028, 1),
        "edge": (0.003, 0.003, 0.004, 1),
        "texture": 0.25,
        "strength": 0.8,
    },
}


def create_background_material(profile):
    if profile not in BACKGROUND_PROFILES:
        raise ValueError(f"Unknown background: {profile}")

    cfg = BACKGROUND_PROFILES[profile]

    name = f"Background_{profile}"

    mat = bpy.data.materials.get(name)

    if mat is None:
        mat = bpy.data.materials.new(name)

    mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")

    coords = nodes.new("ShaderNodeTexCoord")

    distance = nodes.new("ShaderNodeVectorMath")
    distance.operation = "DISTANCE"
    distance.inputs[1].default_value = (
        0.5, 0.5, 0.0
    )

    links.new(
        coords.outputs["UV"],
        distance.inputs[0]
    )

    gradient = nodes.new("ShaderNodeValToRGB")

    gradient.color_ramp.elements[0].position = 0.05
    gradient.color_ramp.elements[0].color = cfg["center"]

    gradient.color_ramp.elements[1].position = 0.70
    gradient.color_ramp.elements[1].color = cfg["edge"]

    links.new(
        distance.outputs["Value"],
        gradient.inputs["Fac"]
    )

    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 180
    noise.inputs["Detail"].default_value = 3
    noise.inputs["Roughness"].default_value = 0.7

    links.new(
        coords.outputs["UV"],
        noise.inputs["Vector"]
    )

    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = cfg["texture"]

    links.new(
        gradient.outputs["Color"],
        mix.inputs[1]
    )

    links.new(
        noise.outputs["Fac"],
        mix.inputs[2]
    )

    emission.inputs["Strength"].default_value = (
        cfg["strength"]
    )

    links.new(
        mix.outputs["Color"],
        emission.inputs["Color"]
    )

    links.new(
        emission.outputs["Emission"],
        output.inputs["Surface"]
    )

    return mat


def setup_background(
    profile="cinematic_dark",
    distance=20.0,
):
    scene = bpy.context.scene
    camera = scene.camera

    if camera is None:
        raise RuntimeError("Active camera required")

    if not camera.data.clip_start < distance < camera.data.clip_end:
        raise ValueError("Invalid background distance")

    old = bpy.data.objects.get("CinematicBackground")

    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    corners = camera.data.view_frame(scene=scene)

    if camera.data.type == "PERSP":
        corners = [
            v * (distance / abs(v.z))
            for v in corners
        ]

    width = (
        max(v.x for v in corners)
        - min(v.x for v in corners)
    )

    height = (
        max(v.y for v in corners)
        - min(v.y for v in corners)
    )

    bpy.ops.mesh.primitive_plane_add(size=2)

    plane = bpy.context.object
    plane.name = "CinematicBackground"

    plane.parent = camera
    plane.location = (0, 0, -distance)
    plane.rotation_euler = (0, 0, 0)

    # Overscan accommodates the existing camera zoom.
    plane.scale = (width, height, 1)

    plane.data.materials.append(
        create_background_material(profile)
    )

    scene.render.film_transparent = False

    return plane
