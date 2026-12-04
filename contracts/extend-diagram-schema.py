
import json
import copy
import hashlib
from pathlib import Path
from jsonschema import Draft202012Validator

SOURCE = Path("/tmp/production-original.json")
OUTPUT = Path("/tmp/production-diagram-candidate.json")

original = json.loads(SOURCE.read_text(encoding="utf-8-sig"))
schema = copy.deepcopy(original)
defs = schema["$defs"]

assert "diagramLayer" not in defs

def number(lo, hi):
    return {
        "type": "number",
        "minimum": lo,
        "maximum": hi
    }

def integer(lo, hi):
    return {
        "type": "integer",
        "minimum": lo,
        "maximum": hi
    }

def obj(properties, required):
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False
    }

def ref(name):
    return {"$ref": "#/$defs/" + name}

coord = number(-10000, 10000)
positive = number(0.001, 10000)
ratio = number(0, 1)

identifier = {
    "type": "string",
    "pattern": "^[A-Za-z0-9_-]{1,64}$"
}

paint = {
    "type": "string",
    "pattern": "^(none|#[0-9A-Fa-f]{6})$"
}

animation = {
    "translateX": coord,
    "translateY": coord,
    "rotation": number(-36000, 36000),
    "scale": number(0, 20),
    "opacity": ratio,
    "draw": ratio
}

defs["diagramKeyframe"] = obj(
    {
        "at": ratio,
        "easing": {
            "enum": [
                "linear",
                "easeIn",
                "easeOut",
                "easeInOut"
            ]
        },
        **animation
    },
    ["at"]
)

defs["diagramKeyframe"]["anyOf"] = [
    {"required": [key]}
    for key in animation
]

point = {
    "type": "array",
    "items": coord,
    "minItems": 2,
    "maxItems": 2
}

geometries = {
    "rect": obj(
        {
            "x": coord,
            "y": coord,
            "width": positive,
            "height": positive,
            "rx": number(0, 10000)
        },
        ["x", "y", "width", "height"]
    ),

    "circle": obj(
        {
            "cx": coord,
            "cy": coord,
            "r": positive
        },
        ["cx", "cy", "r"]
    ),

    "ellipse": obj(
        {
            "cx": coord,
            "cy": coord,
            "rx": positive,
            "ry": positive
        },
        ["cx", "cy", "rx", "ry"]
    ),

    "line": obj(
        {
            "x1": coord,
            "y1": coord,
            "x2": coord,
            "y2": coord
        },
        ["x1", "y1", "x2", "y2"]
    ),

    "polygon": obj(
        {
            "points": {
                "type": "array",
                "items": point,
                "minItems": 3,
                "maxItems": 500
            }
        },
        ["points"]
    ),

    "polyline": obj(
        {
            "points": {
                "type": "array",
                "items": point,
                "minItems": 2,
                "maxItems": 500
            }
        },
        ["points"]
    ),

    "path": obj(
        {
            "d": {
                "type": "string",
                "minLength": 1,
                "maxLength": 10000,
                "pattern": (
                    r"^\s*[Mm]"
                    r"[MmZzLlHhVvCcSsQqTtAaEe"
                    r"0-9.,+\s-]*$"
                )
            }
        },
        ["d"]
    ),

    "text": obj(
        {
            "x": coord,
            "y": coord,
            "text": {
                "type": "string",
                "minLength": 1,
                "maxLength": 500,
                "pattern": r"\S"
            },
            "fontSize": number(8, 200),
            "fontWeight": integer(100, 900),
            "textAnchor": {
                "enum": ["start", "middle", "end"]
            },
            "direction": {
                "enum": ["ltr", "rtl"]
            }
        },
        ["x", "y", "text"]
    )
}

common_object = {
    "id": identifier,
    "fill": paint,
    "stroke": paint,
    "strokeWidth": number(0, 100),
    "opacity": ratio,
    "zIndex": integer(0, 1000),
    "pivotX": coord,
    "pivotY": coord,
    "startRatio": ratio,
    "endRatio": ratio,
    "keyframes": {
        "type": "array",
        "maxItems": 100,
        "items": ref("diagramKeyframe")
    }
}

variants = []

for primitive, geometry in geometries.items():
    properties = copy.deepcopy(common_object)

    properties["type"] = {"const": primitive}
    properties["geometry"] = geometry

    if primitive == "text":
        properties["keyframes"]["items"] = {
            "allOf": [
                ref("diagramKeyframe"),
                {
                    "not": {
                        "required": ["draw"]
                    }
                }
            ]
        }

    variants.append(
        obj(
            properties,
            ["id", "type", "geometry"]
        )
    )

defs["diagramObject"] = {
    "oneOf": variants
}

asset_properties = defs["assetLayer"]["properties"]

common_layer_keys = [
    "id",
    "startRatio",
    "endRatio",
    "opacity",
    "zIndex",
    "fadeInSeconds",
    "fadeOutSeconds",
    "x",
    "y",
    "width",
    "height"
]

layer_properties = {
    key: copy.deepcopy(asset_properties[key])
    for key in common_layer_keys
}

layer_properties.update({
    "type": {"const": "diagram"},
    "viewBoxWidth": number(1, 10000),
    "viewBoxHeight": number(1, 10000),
    "objects": {
        "type": "array",
        "minItems": 1,
        "maxItems": 100,
        "items": ref("diagramObject")
    }
})

defs["diagramLayer"] = obj(
    layer_properties,
    [
        "id",
        "type",
        "startRatio",
        "endRatio",
        "x",
        "y",
        "width",
        "height",
        "objects"
    ]
)

defs["layer"]["oneOf"].append(
    ref("diagramLayer")
)

Draft202012Validator.check_schema(schema)

# Confirm that no existing definitions were changed.
for name, definition in original["$defs"].items():
    if name != "layer":
        assert defs[name] == definition, name

restored = copy.deepcopy(schema)
restored["$defs"]["layer"] = original["$defs"]["layer"]

for name in [
    "diagramLayer",
    "diagramObject",
    "diagramKeyframe"
]:
    del restored["$defs"][name]

assert restored == original

OUTPUT.write_text(
    json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8"
)

print("SCHEMA STRUCTURE: PASS")
print("EXISTING DEFINITIONS PRESERVED: PASS")
print("SUPPORTED PRIMITIVES:", len(geometries))
print("SUPPORTED LAYER TYPES:", len(defs["layer"]["oneOf"]))
print("CANDIDATE FILE:", OUTPUT)
print("CANDIDATE SIZE:", OUTPUT.stat().st_size)
print("CANDIDATE SHA256:", hashlib.sha256(
    OUTPUT.read_bytes()
).hexdigest())
print("SCHEMA CANDIDATE CREATED SUCCESSFULLY")
