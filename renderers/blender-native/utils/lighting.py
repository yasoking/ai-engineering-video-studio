
import bpy
from mathutils import Vector


LIGHTING_PROFILES = {
    "engineering_dark": {
        "world_color": (0.025, 0.04, 0.07),
        "world_strength": 0.25,
        "lights": [
            {
                "name": "Key",
                "position": (3, -4, 5),
                "power": 1100,
                "color": (1.0, 0.92, 0.80),
                "size": 4.0,
            },
            {
                "name": "Fill",
                "position": (-4, -2, 2),
                "power": 650,
                "color": (0.65, 0.80, 1.0),
                "size": 3.5,
            },
            {
                "name": "Rim",
                "position": (1, 4, 3),
                "power": 1400,
                "color": (0.75, 0.88, 1.0),
                "size": 3.0,
            },
            {
                "name": "Top",
                "position": (0, 0, 6),
                "power": 850,
                "color": (1.0, 1.0, 1.0),
                "size": 4.0,
            },
        ],
    },
    "engineering_clean": {
        "world_color": (0.18, 0.20, 0.24),
        "world_strength": 0.40,
        "lights": [
            {
                "name": "Key",
                "position": (3, -4, 5),
                "power": 1300,
                "color": (1.0, 1.0, 1.0),
                "size": 5.0,
            },
            {
                "name": "Fill",
                "position": (-4, -2, 3),
                "power": 900,
                "color": (0.85, 0.92, 1.0),
                "size": 4.0,
            },
            {
                "name": "Rim",
                "position": (1, 4, 4),
                "power": 1000,
                "color": (1.0, 1.0, 1.0),
                "size": 4.0,
            },
        ],
    },
}


def point_at(obj, target):
    direction = Vector(target) - obj.location

    if direction.length < 0.000001:
        raise ValueError("Invalid light target")

    obj.rotation_euler = (
        direction.to_track_quat("-Z", "Y")
        .to_euler()
    )


def create_area_light(
    name,
    position,
    power,
    color,
    size,
    target=(0, 0, 0),
):
    data = bpy.data.lights.new(
        name=name,
        type="AREA",
    )

    data.energy = power
    data.color = color
    data.shape = "DISK"
    data.size = size

    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)

    obj.location = position
    point_at(obj, target)

    return obj


def clear_lights():
    for obj in list(bpy.context.scene.objects):
        if obj.type == "LIGHT":
            bpy.data.objects.remove(
                obj,
                do_unlink=True,
            )


def setup_world(color, strength):
    scene = bpy.context.scene

    world = bpy.data.worlds.new(
        "EngineeringStudioWorld"
    )

    scene.world = world
    world.use_nodes = True

    background = world.node_tree.nodes.get(
        "Background"
    )

    background.inputs["Color"].default_value = (
        *color,
        1.0,
    )

    background.inputs["Strength"].default_value = (
        strength
    )

    return world


def setup_studio(
    profile="engineering_dark",
    target=(0, 0, 0),
    scale=1.0,
    intensity=1.0,
):
    if profile not in LIGHTING_PROFILES:
        raise ValueError(
            f"Unknown lighting profile: {profile}"
        )

    if scale <= 0 or intensity <= 0:
        raise ValueError(
            "Scale and intensity must be positive"
        )

    settings = LIGHTING_PROFILES[profile]
    target = Vector(target)

    clear_lights()

    setup_world(
        settings["world_color"],
        settings["world_strength"],
    )

    lights = {}

    for config in settings["lights"]:
        position = (
            target
            + Vector(config["position"]) * scale
        )

        light = create_area_light(
            name=f"Studio_{config['name']}",
            position=position,
            power=(
                config["power"]
                * scale ** 2
                * intensity
            ),
            color=config["color"],
            size=config["size"] * scale,
            target=target,
        )

        lights[config["name"]] = light

    return lights
