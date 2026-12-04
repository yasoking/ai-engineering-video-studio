
import bpy
import sys
import math
import json
import re
import bmesh

from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]

sys.path[:0] = [
    str(ROOT / "utils"),
    str(ROOT / "materials"),
]

from materials import assign_material
from lighting import setup_studio
from camera import create_camera, animate_orbit
from geometry import (
    naca4_profile,
    create_mesh,
    create_box,
    add_bevel,
)
from animation import animate_translation
from render import configure_render, render_sequence
from transparency import configure_transparency


# ==========================================
# 1. LOAD AND VALIDATE JOB
# ==========================================

if "--" not in sys.argv:
    raise ValueError("JSON job path is required")

args = sys.argv[sys.argv.index("--") + 1:]

if len(args) != 1:
    raise ValueError("Expected exactly one JSON job path")

job_path = Path(args[0]).resolve()

with job_path.open("r", encoding="utf-8-sig") as file:
    job = json.load(file)


def number(data, key, default, minimum, maximum):
    value = data.get(key, default)

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not minimum <= value <= maximum
    ):
        raise ValueError(f"Invalid parameter: {key}")

    return float(value)


def identifier(key, pattern):
    value = job.get(key)

    if not isinstance(value, str):
        raise ValueError(f"Invalid {key}")

    if not re.fullmatch(pattern, value):
        raise ValueError(f"Invalid {key}")

    return value


production_id = identifier(
    "productionId", r"video-\d+"
)

scene_id = identifier(
    "sceneId", r"S\d{3,}"
)

asset_id = identifier(
    "assetId", r"[A-Za-z0-9_-]{1,64}"
)

if job.get("template") != "wing":
    raise ValueError("Unsupported template")

quality = job.get("quality", "standard")

if quality not in (
    "draft", "standard", "professional", "premium"
):
    raise ValueError("Invalid quality profile")

transparent = job.get("transparent", True)

if not isinstance(transparent, bool):
    raise ValueError("Invalid transparency setting")

geometry = job.get("geometry", {})
animation = job.get("animation", {})
resolution = job.get("resolution", {})

if not all(
    isinstance(value, dict)
    for value in (geometry, animation, resolution)
):
    raise ValueError("Invalid job configuration")


# ==========================================
# 2. GEOMETRY PARAMETERS
# ==========================================

NACA = geometry.get("naca", "2412")

if not isinstance(NACA, str):
    raise ValueError("NACA code must be a string")

SPAN = number(
    geometry, "span", 2.0, 0.2, 20.0
)

ROOT_CHORD = number(
    geometry, "rootChord", 0.4, 0.05, 5.0
)

TIP_CHORD = number(
    geometry, "tipChord", 0.25, 0.03, 5.0
)

SWEEP = number(
    geometry, "sweepDegrees", 10, -45, 60
)

DIHEDRAL = number(
    geometry, "dihedralDegrees", 5, -30, 30
)

TWIST = number(
    geometry, "twistDegrees", -2, -20, 20
)

RIB_COUNT = geometry.get("ribCount", 11)

if type(RIB_COUNT) is not int:
    raise ValueError("ribCount must be an integer")

if not 3 <= RIB_COUNT <= 41:
    raise ValueError("Invalid rib count")

HALF_SPAN = SPAN / 2.0

SAMPLES = 80

upper, lower = naca4_profile(NACA, SAMPLES)


# ==========================================
# 3. ANIMATION PARAMETERS
# ==========================================

animation_type = animation.get("type", "orbit")

if animation_type not in (
    "static", "orbit", "exploded", "assembly"
):
    raise ValueError("Unsupported animation type")

duration = number(
    animation, "durationSeconds", 3, 1, 60
)

camera_orbit = animation.get(
    "cameraOrbit", animation_type != "static"
)

if not isinstance(camera_orbit, bool):
    raise ValueError("Invalid cameraOrbit value")

width = resolution.get("width", 1280)
height = resolution.get("height", 720)
fps = resolution.get("fps", 24)

if any(
    type(value) is not int
    for value in (width, height, fps)
):
    raise ValueError("Resolution and FPS must be integers")

if (width, height) not in (
    (1280, 720),
    (1920, 1080),
    (720, 1280),
    (1080, 1920),
):
    raise ValueError("Unsupported resolution")

if fps not in (12, 24, 25, 30, 60):
    raise ValueError("Unsupported FPS")

TOTAL_FRAMES = math.ceil(duration * fps)


# ==========================================
# 4. OUTPUT MANAGEMENT
# ==========================================

OUT = (
    Path(__file__).resolve().parents[3].parent
    / "ai-video-studio"
    / "output"
    / "native-assets"
    / production_id
    / scene_id
    / asset_id
)

FRAMES = OUT / "frames"

if FRAMES.exists() and any(FRAMES.glob("frame_*.png")):
    raise RuntimeError("Output already contains rendered frames")

OUT.mkdir(parents=True, exist_ok=True)


# ==========================================
# 5. WING GEOMETRY FUNCTIONS
# ==========================================

def chord_at(y):
    fraction = abs(y) / HALF_SPAN

    return (
        ROOT_CHORD
        + (TIP_CHORD - ROOT_CHORD) * fraction
    )


def transform(x, z, y):
    fraction = abs(y) / HALF_SPAN
    chord = chord_at(y)

    angle = math.radians(TWIST * fraction)

    pivot = 0.25 * chord

    x = x * chord - pivot
    z = z * chord

    sweep = abs(y) * math.tan(math.radians(SWEEP))

    dihedral = abs(y) * math.tan(
        math.radians(DIHEDRAL)
    )

    return (
        x * math.cos(angle)
        + z * math.sin(angle)
        + pivot
        + sweep,

        y,

        -x * math.sin(angle)
        + z * math.cos(angle)
        + dihedral,
    )


def recalculate_normals(obj):
    bm = bmesh.new()

    bm.from_mesh(obj.data)

    bmesh.ops.recalc_face_normals(
        bm,
        faces=list(bm.faces),
    )

    bm.to_mesh(obj.data)
    bm.free()


def skin(name, profile, reverse=False):
    stations = 40

    ys = [
        -HALF_SPAN + SPAN * i / stations
        for i in range(stations + 1)
    ]

    n = len(profile)

    vertices = [
        transform(x, z, y)
        for y in ys
        for x, z in profile
    ]

    faces = []

    for i in range(len(ys) - 1):
        for j in range(n - 1):

            a = i * n + j

            face = (
                a,
                a + n,
                a + n + 1,
                a + 1,
            )

            faces.append(
                face[::-1] if reverse else face
            )

    obj = create_mesh(name, vertices, faces)

    modifier = obj.modifiers.new(
        "Skin thickness", "SOLIDIFY"
    )

    modifier.thickness = (
        0.00375 * min(ROOT_CHORD, TIP_CHORD)
    )

    modifier.offset = -1

    for polygon in obj.data.polygons:
        polygon.use_smooth = True

    assign_material(obj, "fiberglass_white")

    return obj


def rib(y, index):
    profile = upper + lower[-2:0:-1]

    n = len(profile)

    thickness = 0.0075 * chord_at(y)

    vertices = []

    for delta in (-thickness / 2, thickness / 2):
        for x, z in profile:

            px, _, pz = transform(x, z, y)

            vertices.append((px, y + delta, pz))

    faces = [
        tuple(range(n)),
        tuple(reversed(range(n, 2 * n))),
    ]

    faces += [
        (
            j,
            j + n,
            (j + 1) % n + n,
            (j + 1) % n,
        )
        for j in range(n)
    ]

    obj = create_mesh(
        f"Rib_{index:02}",
        vertices,
        faces,
    )

    recalculate_normals(obj)

    # Educational rib lightening holes.
    for cx in (0.42, 0.57):
        u = min(upper, key=lambda p: abs(p[0]-cx))
        l = min(lower, key=lambda p: abs(p[0]-cx))
        cz = (u[1]+l[1])/2
        radius = min(0.035, abs(u[1]-l[1])*0.25)*chord_at(y)
        if radius <= thickness:
            continue
        px, _, pz = transform(cx, cz, y)
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius,
            depth=thickness*4, location=(px,y,pz), rotation=(math.pi/2,0,0))
        cutter = bpy.context.object
        modifier = obj.modifiers.new("Lightening hole", "BOOLEAN")
        modifier.operation = "DIFFERENCE"
        modifier.solver = "EXACT"
        modifier.object = cutter
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        bpy.data.objects.remove(cutter, do_unlink=True)


    assign_material(obj, "balsa_wood")

    add_bevel(
        obj,
        width=0.0008 * chord_at(y),
        segments=2,
    )

    return obj


def spar(name, x, z, height_ratio, width_ratio):
    ys = [-HALF_SPAN, 0, HALF_SPAN]
    w, h = width_ratio/2, height_ratio/2
    t, a = height_ratio*0.15, width_ratio*0.18
    section = [(-w,-h),(w,-h),(w,-h+t),(a,-h+t),
        (a,h-t),(w,h-t),(w,h),(-w,h),(-w,h-t),
        (-a,h-t),(-a,-h+t),(-w,-h+t)]
    n = len(section)
    vertices = [transform(x+dx,z+dz,y) for y in ys for dx,dz in section]
    faces = [tuple(reversed(range(n))), tuple(range(2*n,3*n))]
    for i in range(2):
        for j in range(n):
            faces.append((i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j))
    obj = create_mesh(name, vertices, faces)
    recalculate_normals(obj)
    assign_material(obj, "carbon_fiber")
    add_bevel(obj, width=0.0005*min(ROOT_CHORD,TIP_CHORD), segments=2)
    return obj


# ==========================================
# 6. BUILD SCENE
# ==========================================

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

settings = configure_render(
    profile=quality,
    transparent=transparent,
    total_frames=TOTAL_FRAMES,
    width=width,
    height=height,
    fps=fps,
)

scene = bpy.context.scene

scene.use_nodes = False

upper_skin = skin(
    "Upper_skin", upper, True
)

lower_skin = skin(
    "Lower_skin", lower, False
)

wing_objects = [upper_skin, lower_skin]

for i in range(RIB_COUNT):

    y = HALF_SPAN * (
        -0.98 + 1.96 * i / (RIB_COUNT - 1)
    )

    wing_objects.append(rib(y, i))

wing_objects.append(
    spar("Main_spar", 0.28, 0.015, 0.065, 0.035)
)

wing_objects.append(
    spar("Rear_spar", 0.72, 0.012, 0.035, 0.025)
)


# ==========================================
# 7. LIGHTING AND BACKGROUND
# ==========================================

target = (
    ROOT_CHORD * 0.5,
    0,
    0,
)

setup_studio(
    "engineering_dark",
    target=target,
    scale=SPAN * 0.35,
    intensity=1.5,
)

if transparent:
    configure_transparency(scene)

else:
    floor = create_box(
        "Studio_floor",
        (SPAN * 100, SPAN * 100, 0.02),
        (0, 0, -SPAN),
    )

    assign_material(floor, "studio_floor")


# ==========================================
# 8. OBJECT ANIMATION
# ==========================================

explosion_distance = 0.75 * ROOT_CHORD

for obj, offset in (
    (upper_skin, (0, 0, explosion_distance)),
    (lower_skin, (0, 0, -explosion_distance)),
):

    original = obj.location.copy()

    exploded = original + Vector(offset)

    if animation_type == "exploded":

        f1 = max(2, round(TOTAL_FRAMES * 0.15))
        f2 = max(f1 + 1, round(TOTAL_FRAMES * 0.45))
        f3 = max(f2 + 1, round(TOTAL_FRAMES * 0.75))

        animate_translation(
            obj, original, original, 1, f1
        )

        animate_translation(
            obj, original, exploded, f1, f2
        )

        animate_translation(
            obj, exploded, exploded, f2, f3
        )

        animate_translation(
            obj, exploded, original, f3, TOTAL_FRAMES
        )

    elif animation_type == "assembly":

        animate_translation(
            obj,
            exploded,
            original,
            1,
            TOTAL_FRAMES,
        )


# ==========================================
# 9. AUTOMATIC CAMERA FRAMING
# ==========================================

scene.frame_set(1)

bpy.context.view_layer.update()

center = Vector(target)

radius = 0.0

# Conservative bounding sphere including
# possible exploded skin displacement.

for obj in wing_objects:

    for vertex in obj.data.vertices:

        point = obj.matrix_world @ vertex.co

        distance = (point - center).length

        if (
            obj in (upper_skin, lower_skin)
            and animation_type in ("exploded", "assembly")
        ):
            distance += explosion_distance

        radius = max(radius, distance)

aspect = width / height

ortho_scale = (
    2.0 * radius * 1.08
    / min(1.0, aspect)
)

camera = create_camera(
    position=(
        target[0] + SPAN * 1.4,
        -SPAN * 1.2,
        SPAN * 0.9,
    ),
    target=target,
    ortho_scale=ortho_scale,
)

if camera_orbit:

    animate_orbit(
        camera,
        target=target,
        radius=max(SPAN * 1.8, radius * 2.5),
        elevation=28,
        start_angle=-55,
        end_angle=-25,
        start_frame=1,
        end_frame=TOTAL_FRAMES,
    )


# ==========================================
# 10. RENDER AND VERIFY
# ==========================================

scene.frame_set(1)

print(
    "PRODUCTION_SETTINGS:",
    json.dumps({
        "productionId": production_id,
        "sceneId": scene_id,
        "assetId": asset_id,
        "naca": NACA,
        "span": SPAN,
        "rootChord": ROOT_CHORD,
        "tipChord": TIP_CHORD,
        "animation": animation_type,
        "totalFrames": TOTAL_FRAMES,
        "settings": settings,
        "transparent": transparent,
    }),
    flush=True,
)

result = render_sequence(FRAMES)

result.update({
    "productionId": production_id,
    "sceneId": scene_id,
    "assetId": asset_id,
    "template": "wing",
    "quality": quality,
    "width": width,
    "height": height,
    "transparent": transparent,
    "outputDirectory": str(OUT),
})

with (OUT / "result.json").open(
    "w", encoding="utf-8"
) as file:

    json.dump(result, file, indent=2)

print(
    "PRODUCTION_RESULT:",
    json.dumps(result),
    flush=True,
)




