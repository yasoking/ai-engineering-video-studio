
import json
import copy
from pathlib import Path
from jsonschema import Draft202012Validator

original = json.loads(
    Path("/tmp/production-original.json").read_text(
        encoding="utf-8-sig"
    )
)

candidate = json.loads(
    Path("/tmp/production-diagram-candidate.json").read_text(
        encoding="utf-8-sig"
    )
)

def layer_validator(schema):
    return Draft202012Validator({
        "$schema": schema["$schema"],
        "$defs": schema["$defs"],
        "$ref": "#/$defs/layer"
    })

old_validator = layer_validator(original)
new_validator = layer_validator(candidate)

BASE = {
    "id": "D001",
    "type": "diagram",
    "startRatio": 0,
    "endRatio": 1,
    "x": 100,
    "y": 100,
    "width": 1000,
    "height": 500,
    "viewBoxWidth": 1000,
    "viewBoxHeight": 500,
    "objects": [
        {
            "id": "object-1",
            "type": "circle",
            "fill": "#38BDF8",
            "geometry": {
                "cx": 250,
                "cy": 250,
                "r": 50
            },
            "keyframes": [
                {"at": 0, "translateX": 0},
                {"at": 1, "translateX": 400}
            ]
        }
    ]
}

passed = 0

def check(name, value, expected, validator=new_validator):
    global passed

    actual = validator.is_valid(value)

    if actual != expected:
        errors = list(validator.iter_errors(value))

        for error in errors:
            print(error.message)

        raise AssertionError(
            f"{name}: expected {expected}, got {actual}"
        )

    passed += 1
    print(f"{name}: PASS")

primitives = {
    "rect": {
        "x": 10,
        "y": 20,
        "width": 100,
        "height": 80
    },
    "circle": {
        "cx": 100,
        "cy": 100,
        "r": 50
    },
    "ellipse": {
        "cx": 100,
        "cy": 100,
        "rx": 50,
        "ry": 25
    },
    "line": {
        "x1": 10,
        "y1": 20,
        "x2": 200,
        "y2": 100
    },
    "polygon": {
        "points": [[0, 0], [100, 0], [50, 100]]
    },
    "polyline": {
        "points": [[0, 0], [100, 100], [200, 0]]
    },
    "path": {
        "d": "M10 10 L100 100 Z"
    },
    "text": {
        "x": 100,
        "y": 100,
        "text": "Engineering diagram",
        "fontSize": 32
    }
}

for primitive, geometry in primitives.items():
    scene = copy.deepcopy(BASE)

    scene["objects"][0]["type"] = primitive
    scene["objects"][0]["geometry"] = geometry

    check(
        f"Valid primitive: {primitive}",
        scene,
        True
    )

negative_tests = [
    (
        "Unsupported primitive",
        lambda s: s["objects"][0].update(type="script")
    ),
    (
        "Negative radius",
        lambda s: s["objects"][0]["geometry"].update(r=-50)
    ),
    (
        "Unknown object property",
        lambda s: s["objects"][0].update(onclick="invalid")
    ),
    (
        "Unsafe paint reference",
        lambda s: s["objects"][0].update(fill="url(#external)")
    ),
    (
        "Invalid keyframe time",
        lambda s: s["objects"][0]["keyframes"][0].update(at=1.5)
    ),
    (
        "Invalid animation scale",
        lambda s: s["objects"][0]["keyframes"][0].update(scale=-1)
    ),
    (
        "Invalid easing",
        lambda s: s["objects"][0]["keyframes"][0].update(easing="invalid")
    ),
    (
        "Empty diagram",
        lambda s: s.update(objects=[])
    ),
    (
        "Invalid layer width",
        lambda s: s.update(width=3000)
    ),
    (
        "Unknown layer property",
        lambda s: s.update(unknownProperty=True)
    ),
    (
        "Null opacity",
        lambda s: s.update(opacity=None)
    ),
    (
        "Missing geometry",
        lambda s: s["objects"][0].pop("geometry")
    ),
    (
        "Keyframe without animation property",
        lambda s: s["objects"][0].update(keyframes=[{"at": 0}])
    ),
    (
        "Invalid SVG path characters",
        lambda s: s["objects"][0].update(
            type="path",
            geometry={"d": "<script>"}
        )
    ),
    (
        "Text with draw animation",
        lambda s: s["objects"][0].update(
            type="text",
            geometry={
                "x": 100,
                "y": 100,
                "text": "Test"
            },
            keyframes=[{"at": 0, "draw": 0}]
        )
    )
]

for name, modify in negative_tests:
    scene = copy.deepcopy(BASE)
    modify(scene)
    check(name, scene, False)

legacy_layers = [
    {
        "id": "A001",
        "type": "asset",
        "assetId": "asset-1",
        "startRatio": 0,
        "endRatio": 1,
        "x": 100,
        "y": 100,
        "width": 1000,
        "height": 500
    },
    {
        "id": "T001",
        "type": "text",
        "startRatio": 0,
        "endRatio": 1,
        "x": 100,
        "y": 100,
        "width": 1000,
        "text": "Existing text layer",
        "fontSize": 48,
        "color": "#FFFFFF"
    },
    {
        "id": "AR001",
        "type": "arrow",
        "startRatio": 0,
        "endRatio": 1,
        "x1": 100,
        "y1": 100,
        "x2": 500,
        "y2": 400,
        "color": "#38BDF8"
    }
]

for layer in legacy_layers:
    check(
        f"Original schema: {layer['type']}",
        layer,
        True,
        old_validator
    )

    check(
        f"Candidate compatibility: {layer['type']}",
        layer,
        True
    )

check(
    "Original schema rejects native diagrams",
    BASE,
    False,
    old_validator
)

check(
    "Candidate schema accepts native diagrams",
    BASE,
    True
)

print("=" * 50)
print(f"TOTAL TESTS PASSED: {passed}/31")
print("ALL SCHEMA REGRESSION TESTS PASSED")
