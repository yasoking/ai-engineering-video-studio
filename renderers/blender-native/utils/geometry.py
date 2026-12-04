
import bpy
import math


def naca4_profile(code="2412", samples=80):
    code = str(code)

    if len(code) != 4 or not code.isascii() or not code.isdigit():
        raise ValueError("Expected a four-digit NACA code")

    if not 10 <= samples <= 500:
        raise ValueError("Invalid sample count")

    m = int(code[0]) / 100.0
    p = int(code[1]) / 10.0
    t = int(code[2:]) / 100.0

    if not 0 < t < 0.5:
        raise ValueError("Invalid airfoil thickness")

    if m > 0 and not 0 < p < 1:
        raise ValueError("Invalid camber position")

    upper = []
    lower = []

    for i in range(samples + 1):

        beta = math.pi * i / samples

        x = 0.5 * (1.0 - math.cos(beta))

        yt = 5.0 * t * (
            0.2969 * math.sqrt(x)
            - 0.1260 * x
            - 0.3516 * x ** 2
            + 0.2843 * x ** 3
            - 0.1036 * x ** 4
        )

        if m == 0:
            yc = 0.0
            dyc = 0.0

        elif x < p:
            yc = m / p ** 2 * (
                2 * p * x - x ** 2
            )

            dyc = (
                2 * m / p ** 2
                * (p - x)
            )

        else:
            yc = m / (1 - p) ** 2 * (
                1 - 2 * p + 2 * p * x - x ** 2
            )

            dyc = (
                2 * m / (1 - p) ** 2
                * (p - x)
            )

        theta = math.atan(dyc)

        upper.append((
            x - yt * math.sin(theta),
            yc + yt * math.cos(theta),
        ))

        lower.append((
            x + yt * math.sin(theta),
            yc - yt * math.cos(theta),
        ))

    return upper, lower


def create_mesh(name, vertices, faces):

    mesh = bpy.data.meshes.new(name + "_Mesh")

    mesh.from_pydata(vertices, [], faces)

    mesh.validate()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)

    bpy.context.scene.collection.objects.link(obj)

    return obj


def wing_section(
    code="2412",
    chord=0.4,
    span_position=0.0,
    sweep_offset=0.0,
    dihedral_offset=0.0,
    twist_degrees=0.0,
    samples=80,
):
    if chord <= 0:
        raise ValueError("Chord must be positive")

    upper, lower = naca4_profile(
        code,
        samples,
    )

    profile = upper + lower[-2:0:-1]

    angle = math.radians(twist_degrees)

    pivot = 0.25 * chord

    vertices = []

    for x, z in profile:

        x = x * chord - pivot
        z = z * chord

        rotated_x = (
            x * math.cos(angle)
            + z * math.sin(angle)
        )

        rotated_z = (
            -x * math.sin(angle)
            + z * math.cos(angle)
        )

        vertices.append((
            rotated_x + pivot + sweep_offset,
            span_position,
            rotated_z + dihedral_offset,
        ))

    return vertices


def create_wing(
    name="EngineeringWing",
    code="2412",
    span=2.0,
    root_chord=0.4,
    tip_chord=0.25,
    sweep_degrees=10.0,
    dihedral_degrees=5.0,
    twist_degrees=-2.0,
    stations=20,
    samples=80,
):
    if min(span, root_chord, tip_chord) <= 0:
        raise ValueError("Invalid wing dimensions")

    if not 1 <= stations <= 100:
        raise ValueError("Invalid station count")

    if abs(sweep_degrees) >= 80:
        raise ValueError("Invalid sweep angle")

    if abs(dihedral_degrees) >= 80:
        raise ValueError("Invalid dihedral angle")

    half_span = span / 2.0

    vertices = []
    faces = []

    for i in range(2 * stations + 1):

        y = half_span * (
            i / stations - 1.0
        )

        fraction = abs(y) / half_span

        chord = (
            root_chord
            + (tip_chord - root_chord)
            * fraction
        )

        sweep = abs(y) * math.tan(
            math.radians(sweep_degrees)
        )

        dihedral = abs(y) * math.tan(
            math.radians(dihedral_degrees)
        )

        section = wing_section(
            code=code,
            chord=chord,
            span_position=y,
            sweep_offset=sweep,
            dihedral_offset=dihedral,
            twist_degrees=twist_degrees * fraction,
            samples=samples,
        )

        vertices.extend(section)

    section_size = len(section)

    for i in range(2 * stations):

        for j in range(section_size):

            a = i * section_size + j

            b = (
                i * section_size
                + (j + 1) % section_size
            )

            c = b + section_size
            d = a + section_size

            faces.append((a, b, c, d))

    faces.append(
        tuple(reversed(range(section_size)))
    )

    offset = 2 * stations * section_size

    faces.append(tuple(
        offset + j
        for j in range(section_size)
    ))

    return create_mesh(
        name,
        vertices,
        faces,
    )


def create_box(
    name,
    dimensions=(1, 1, 1),
    location=(0, 0, 0),
):
    if min(dimensions) <= 0:
        raise ValueError("Invalid box dimensions")

    bpy.ops.mesh.primitive_cube_add(
        size=1,
        location=location,
    )

    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions

    bpy.ops.object.transform_apply(
        location=False,
        rotation=False,
        scale=True,
    )

    return obj


def create_cylinder(
    name,
    radius=0.1,
    length=1.0,
    location=(0, 0, 0),
    rotation=(0, 0, 0),
    segments=64,
):
    if radius <= 0 or length <= 0:
        raise ValueError("Invalid cylinder dimensions")

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=segments,
        radius=radius,
        depth=length,
        location=location,
        rotation=rotation,
    )

    obj = bpy.context.object
    obj.name = name

    return obj


def add_bevel(obj, width=0.002, segments=3):

    if width <= 0 or segments < 1:
        raise ValueError("Invalid bevel parameters")

    modifier = obj.modifiers.new(
        name="EngineeringBevel",
        type="BEVEL",
    )

    modifier.width = width
    modifier.segments = segments

    return modifier


def smooth_mesh(obj):

    for polygon in obj.data.polygons:
        polygon.use_smooth = True

    return obj
