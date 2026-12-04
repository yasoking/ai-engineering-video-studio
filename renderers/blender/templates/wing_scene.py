import bpy
import math
import json
import os

from pathlib import Path
from mathutils import Vector


# --------------------------------------------------
# INPUT
# --------------------------------------------------

input_path = os.environ.get("BLENDER_SCENE_INPUT")
output_path = os.environ.get("BLENDER_FRAME_OUTPUT")

if not input_path or not output_path:
    raise ValueError("Missing Blender environment variables")

data = json.loads(
    Path(input_path).read_text(encoding="utf-8")
)

visual = data["visualData"]
resolution = data["resolution"]
timing = data["timing"]

span = float(visual.get("span", 2.0))
root_chord = float(visual.get("rootChord", 0.4))
tip_chord = float(visual.get("tipChord", 0.25))

sweep = math.radians(
    float(visual.get("sweepDegrees", 10))
)

dihedral = math.radians(
    float(visual.get("dihedralDegrees", 5))
)

twist = math.radians(
    float(visual.get("twistDegrees", -2))
)

naca = str(visual.get("naca", "2412"))

fps = int(resolution["fps"])
total_frames = int(timing["totalFrames"])

if not 0.1 <= span <= 100:
    raise ValueError("Invalid wingspan")

if not 0.01 <= root_chord <= span:
    raise ValueError("Invalid root chord")

if not 0.01 <= tip_chord <= span:
    raise ValueError("Invalid tip chord")

if len(naca) != 4 or not naca.isascii() or not naca.isdigit():
    raise ValueError("Expected a NACA four-digit airfoil")

if not 1 <= total_frames <= 36000:
    raise ValueError("Invalid frame count")

if abs(sweep) > math.radians(60):
    raise ValueError("Unsupported sweep angle")

if abs(dihedral) > math.radians(45):
    raise ValueError("Unsupported dihedral angle")

if abs(twist) > math.radians(20):
    raise ValueError("Unsupported twist angle")


# --------------------------------------------------
# CLEAR SCENE
# --------------------------------------------------

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene

scene.render.engine = "BLENDER_WORKBENCH"

scene.render.resolution_x = int(resolution["width"])
scene.render.resolution_y = int(resolution["height"])
scene.render.resolution_percentage = 100

scene.render.fps = fps
scene.render.fps_base = 1.0

scene.frame_start = 1
scene.frame_end = total_frames

scene.render.threads_mode = "FIXED"
scene.render.threads = 4


# --------------------------------------------------
# NACA FOUR-DIGIT AIRFOIL
# --------------------------------------------------

def naca_coordinates(code, samples=48):

    m = int(code[0]) / 100.0
    p = int(code[1]) / 10.0
    t = int(code[2:]) / 100.0

    if t <= 0 or t > 0.40:
        raise ValueError("Unsupported airfoil thickness")

    if m > 0 and p == 0:
        raise ValueError("Invalid camber position")

    upper = []
    lower = []

    for i in range(samples + 1):

        beta = math.pi * i / samples

        x = 0.5 * (1 - math.cos(beta))

        yt = 5 * t * (
            0.2969 * math.sqrt(x)
            - 0.1260 * x
            - 0.3516 * x**2
            + 0.2843 * x**3
            - 0.1036 * x**4
        )

        yc = 0.0
        slope = 0.0

        if m > 0 and p > 0:

            if x < p:

                yc = m / p**2 * (
                    2 * p * x - x**2
                )

                slope = 2 * m / p**2 * (
                    p - x
                )

            else:

                yc = m / (1 - p)**2 * (
                    1 - 2*p + 2*p*x - x**2
                )

                slope = 2 * m / (1-p)**2 * (
                    p - x
                )

        theta = math.atan(slope)

        upper.append((
            x - yt * math.sin(theta),
            yc + yt * math.cos(theta)
        ))

        lower.append((
            x + yt * math.sin(theta),
            yc - yt * math.cos(theta)
        ))

    # Avoid duplicate leading and trailing edges.
    return upper + list(reversed(lower[1:-1]))


profile = naca_coordinates(naca)

points_per_section = len(profile)


# --------------------------------------------------
# PARAMETRIC WING MESH
# --------------------------------------------------

vertices = []
faces = []

sections = 24
half_span = span / 2

for i in range(sections + 1):

    y = -half_span + span * i / sections

    fraction = abs(y) / half_span

    chord = (
        root_chord
        + (tip_chord - root_chord) * fraction
    )

    local_twist = twist * fraction

    leading_edge = abs(y) * math.tan(sweep)

    height = abs(y) * math.tan(dihedral)

    for x, z in profile:

        # Rotate around the quarter-chord axis.
        local_x = (x - 0.25) * chord
        local_z = z * chord

        rotated_x = (
            local_x * math.cos(local_twist)
            + local_z * math.sin(local_twist)
        )

        rotated_z = (
            -local_x * math.sin(local_twist)
            + local_z * math.cos(local_twist)
        )

        vertices.append((
            leading_edge + 0.25 * chord + rotated_x,
            y,
            height + rotated_z
        ))


for section in range(sections):

    offset_a = section * points_per_section
    offset_b = (section + 1) * points_per_section

    for j in range(points_per_section):

        k = (j + 1) % points_per_section

        faces.append((
            offset_a + j,
            offset_a + k,
            offset_b + k,
            offset_b + j
        ))


# Close both wing tips.
faces.append(
    tuple(reversed(range(points_per_section)))
)

last_offset = sections * points_per_section

faces.append(
    tuple(
        last_offset + j
        for j in range(points_per_section)
    )
)

mesh = bpy.data.meshes.new("ParametricWingMesh")
mesh.from_pydata(vertices, [], faces)
mesh.update()

wing = bpy.data.objects.new("ParametricWing", mesh)

bpy.context.collection.objects.link(wing)

wing.color = (0.10, 0.48, 0.82, 1.0)

bpy.context.view_layer.objects.active = wing
wing.select_set(True)

# Ensure consistent outward-facing normals.
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")

for polygon in mesh.polygons:
    polygon.use_smooth = True


# --------------------------------------------------
# WORKBENCH APPEARANCE
# --------------------------------------------------

shading = scene.display.shading

shading.light = "STUDIO"
shading.color_type = "OBJECT"

shading.show_shadows = True
shading.show_cavity = False
shading.cavity_type = "BOTH"

shading.show_object_outline = True

shading.background_type = "WORLD"

scene.world.color = (0.025, 0.04, 0.075)

# Lower anti-aliasing cost for technical animations.
scene.display.render_aa = "FXAA"

# --------------------------------------------------
# CAMERA
# --------------------------------------------------

bpy.ops.object.camera_add()

camera = bpy.context.object

scene.camera = camera

camera.data.type = "ORTHO"

model_size = max(
    span,
    root_chord,
    tip_chord,
    abs(half_span * math.tan(sweep)) + root_chord,
    abs(half_span * math.tan(dihedral))
)

camera.data.ortho_scale = model_size * 1.8

target = Vector((
    root_chord * 0.4,
    0,
    half_span * math.tan(dihedral) * 0.4
))

distance = model_size * 2.5

camera.data.clip_end = distance * 10


def position_camera(angle_degrees):

    angle = math.radians(angle_degrees)

    camera.location = target + Vector((
        distance * math.cos(angle),
        distance * math.sin(angle),
        distance * 0.65
    ))

    direction = target - camera.location

    camera.rotation_euler = direction.to_track_quat(
        "-Z", "Y"
    ).to_euler()


position_camera(-65)

camera.keyframe_insert(
    data_path="location",
    frame=1
)

camera.keyframe_insert(
    data_path="rotation_euler",
    frame=1
)

if total_frames > 1:

    position_camera(-25)

    camera.keyframe_insert(
        data_path="location",
        frame=total_frames
    )

    camera.keyframe_insert(
        data_path="rotation_euler",
        frame=total_frames
    )


# --------------------------------------------------
# OUTPUT
# --------------------------------------------------

scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.compression = 15

scene.render.filepath = output_path

scene.frame_set(1)

print(
    f"Rendering NACA {naca} wing: "
    f"{len(vertices)} vertices, "
    f"{len(faces)} faces, "
    f"{total_frames} frames"
)

bpy.ops.render.render(animation=True)