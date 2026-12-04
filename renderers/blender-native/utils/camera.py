
import bpy
import math
from mathutils import Vector


def point_at(camera, target):
    direction = Vector(target) - camera.location

    if direction.length < 0.000001:
        raise ValueError("Invalid camera target")

    camera.rotation_euler = (
        direction.to_track_quat("-Z", "Y")
        .to_euler()
    )


def create_camera(
    position=(3, -4, 2.5),
    target=(0, 0, 0),
    projection="ORTHO",
    ortho_scale=3.5,
    focal_length=50,
):
    if projection not in ("ORTHO", "PERSP"):
        raise ValueError("Invalid camera projection")

    if ortho_scale <= 0 or focal_length <= 0:
        raise ValueError("Invalid camera parameters")

    data = bpy.data.cameras.new(
        "EngineeringCamera"
    )

    data.type = projection
    data.ortho_scale = ortho_scale
    data.lens = focal_length
    data.clip_start = 0.01
    data.clip_end = 1000

    camera = bpy.data.objects.new(
        "EngineeringCamera",
        data,
    )

    bpy.context.scene.collection.objects.link(
        camera
    )

    camera.location = position
    point_at(camera, target)

    bpy.context.scene.camera = camera

    return camera


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def validate_frames(start_frame, end_frame):
    if start_frame < 1 or end_frame <= start_frame:
        raise ValueError("Invalid frame range")


def animate_orbit(
    camera,
    target=(0, 0, 0),
    radius=4.0,
    elevation=25,
    start_angle=-60,
    end_angle=30,
    start_frame=1,
    end_frame=72,
):
    validate_frames(start_frame, end_frame)

    if radius <= 0:
        raise ValueError("Radius must be positive")

    if not -89 < elevation < 89:
        raise ValueError("Invalid elevation")

    target = Vector(target)
    elevation_rad = math.radians(elevation)

    camera.rotation_mode = "QUATERNION"
    previous_rotation = None

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        t = smoothstep(t)

        angle = math.radians(
            start_angle
            + (end_angle - start_angle) * t
        )

        camera.location = target + Vector((
            radius * math.cos(elevation_rad)
            * math.cos(angle),

            radius * math.cos(elevation_rad)
            * math.sin(angle),

            radius * math.sin(elevation_rad),
        ))

        direction = target - camera.location

        rotation = direction.to_track_quat(
            "-Z", "Y"
        )

        if previous_rotation is not None:
            rotation.make_compatible(
                previous_rotation
            )

        camera.rotation_quaternion = rotation
        previous_rotation = rotation.copy()

        camera.keyframe_insert(
            data_path="location",
            frame=frame,
        )

        camera.keyframe_insert(
            data_path="rotation_quaternion",
            frame=frame,
        )


def animate_move(
    camera,
    start_position,
    end_position,
    start_target=(0, 0, 0),
    end_target=(0, 0, 0),
    start_frame=1,
    end_frame=72,
):
    validate_frames(start_frame, end_frame)

    start_position = Vector(start_position)
    end_position = Vector(end_position)

    start_target = Vector(start_target)
    end_target = Vector(end_target)

    camera.rotation_mode = "QUATERNION"
    previous_rotation = None

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        t = smoothstep(t)

        camera.location = start_position.lerp(
            end_position, t
        )

        target = start_target.lerp(
            end_target, t
        )

        direction = target - camera.location

        if direction.length < 0.000001:
            raise ValueError(
                "Camera intersects its target"
            )

        rotation = direction.to_track_quat(
            "-Z", "Y"
        )

        if previous_rotation is not None:
            rotation.make_compatible(
                previous_rotation
            )

        camera.rotation_quaternion = rotation
        previous_rotation = rotation.copy()

        camera.keyframe_insert(
            data_path="location",
            frame=frame,
        )

        camera.keyframe_insert(
            data_path="rotation_quaternion",
            frame=frame,
        )


def animate_zoom(
    camera,
    start_value,
    end_value,
    start_frame=1,
    end_frame=72,
):
    validate_frames(start_frame, end_frame)

    if start_value <= 0 or end_value <= 0:
        raise ValueError("Invalid zoom values")

    property_name = (
        "ortho_scale"
        if camera.data.type == "ORTHO"
        else "lens"
    )

    for frame in range(start_frame, end_frame + 1):
        t = (
            (frame - start_frame)
            / (end_frame - start_frame)
        )

        t = smoothstep(t)

        value = (
            start_value
            + (end_value - start_value) * t
        )

        setattr(
            camera.data,
            property_name,
            value,
        )

        camera.data.keyframe_insert(
            data_path=property_name,
            frame=frame,
        )
