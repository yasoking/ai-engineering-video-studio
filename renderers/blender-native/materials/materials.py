
import bpy

MATERIAL_LIBRARY = {
    "aluminum": {
        "color": (0.58, 0.62, 0.68, 1.0),
        "metallic": 1.0,
        "roughness": 0.32,
    },
    "steel": {
        "color": (0.42, 0.46, 0.52, 1.0),
        "metallic": 1.0,
        "roughness": 0.22,
    },
    "anodized_blue": {
        "color": (0.025, 0.18, 0.42, 1.0),
        "metallic": 0.85,
        "roughness": 0.28,
    },
    "carbon_fiber": {
        "color": (0.025, 0.028, 0.035, 1.0),
        "metallic": 0.15,
        "roughness": 0.30,
    },
    "gold_alloy": {
        "color": (0.75, 0.43, 0.12, 1.0),
        "metallic": 0.9,
        "roughness": 0.30,
    },
    "plastic": {
        "color": (0.065, 0.075, 0.09, 1.0),
        "metallic": 0.0,
        "roughness": 0.45,
    },
    "rubber": {
        "color": (0.012, 0.012, 0.015, 1.0),
        "metallic": 0.0,
        "roughness": 0.82,
    },
    "highlight_yellow": {
        "color": (1.0, 0.65, 0.015, 1.0),
        "metallic": 0.0,
        "roughness": 0.35,
    },
    "studio_floor": {
        "color": (0.012, 0.022, 0.045, 1.0),
        "metallic": 0.0,
        "roughness": 0.85,
    },
}


def get_material(name):
    if name not in MATERIAL_LIBRARY:
        raise ValueError(
            f"Unknown material: {name}"
        )

    material_name = f"Engineering_{name}"

    existing = bpy.data.materials.get(material_name)

    if existing is not None:
        return existing

    settings = MATERIAL_LIBRARY[name]

    mat = bpy.data.materials.new(material_name)
    mat.use_nodes = True
    mat.diffuse_color = settings["color"]

    bsdf = mat.node_tree.nodes.get(
        "Principled BSDF"
    )

    bsdf.inputs["Base Color"].default_value = (
        settings["color"]
    )
    bsdf.inputs["Metallic"].default_value = (
        settings["metallic"]
    )
    bsdf.inputs["Roughness"].default_value = (
        settings["roughness"]
    )

    return mat


def assign_material(obj, name):
    material = get_material(name)

    if not hasattr(obj.data, "materials"):
        raise TypeError(
            f"Object {obj.name} does not support materials"
        )

    obj.data.materials.clear()
    obj.data.materials.append(material)

    return material


def create_all_materials():
    return {
        name: get_material(name)
        for name in MATERIAL_LIBRARY
    }
MATERIAL_LIBRARY.update({"balsa_wood": {"color": (0.65, 0.43, 0.23, 1.0), "metallic": 0.0, "roughness": 0.65}, "fiberglass_white": {"color": (0.82, 0.85, 0.88, 1.0), "metallic": 0.0, "roughness": 0.38}})
