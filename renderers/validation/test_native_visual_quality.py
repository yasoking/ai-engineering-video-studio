
import copy
import math
import visual_quality

from visual_quality import analyze_visual_coverage

assert visual_quality.__file__ == "/tmp/visual_quality.py"

print("MODULE:", visual_quality.__file__)

BASE_OBJECT = {
    "id": "circle-1",
    "type": "circle",
    "geometry": {
        "cx": 250,
        "cy": 250,
        "r": 100
    },
    "stroke": "#38BDF8",
    "strokeWidth": 3
}

BASE_DIAGRAM = {
    "id": "diagram-1",
    "type": "diagram",
    "x": 100,
    "y": 100,
    "width": 1000,
    "height": 500,
    "startRatio": 0,
    "endRatio": 1,
    "objects": [BASE_OBJECT]
}

BASE_ASSET = {
    "id": "asset-layer-1",
    "type": "asset",
    "assetId": "asset-1",
    "width": 1000,
    "height": 500,
    "startRatio": 0,
    "endRatio": 1
}

passed = 0


def diagram(**changes):
    layer = copy.deepcopy(BASE_DIAGRAM)
    layer.update(changes)
    return layer


def graphical_object(**changes):
    obj = copy.deepcopy(BASE_OBJECT)
    obj.update(changes)
    return obj


def asset(**changes):
    layer = copy.deepcopy(BASE_ASSET)
    layer.update(changes)
    return layer


def check(name, layers, coverage, expected):
    global passed

    scene = {
        "assets": [{"assetId": "asset-1"}],
        "layers": layers
    }

    result = analyze_visual_coverage(scene)

    assert math.isclose(
        result["visualCoverage"],
        coverage,
        abs_tol=1e-6
    ), (name, result)

    assert result["passed"] == expected, (
        name, result
    )

    passed += 1

    print(
        f"{name}: "
        f"coverage={result['visualCoverage']:.1%}, "
        f"accepted={result['passed']}, "
        "test=PASS"
    )


check(
    "Complete native diagram",
    [diagram()],
    1.0,
    True
)

check(
    "Mixed asset and diagram",
    [
        asset(endRatio=0.55),
        diagram(startRatio=0.45, endRatio=0.95)
    ],
    0.95,
    True
)

check(
    "Sequential asset and diagram",
    [
        asset(endRatio=0.5),
        diagram(startRatio=0.5)
    ],
    1.0,
    True
)

check(
    "Overlapping diagrams",
    [
        diagram(endRatio=0.6),
        diagram(startRatio=0.4, endRatio=0.8)
    ],
    0.8,
    False
)

check(
    "Text-only diagram",
    [
        diagram(objects=[{
            "id": "text-1",
            "type": "text",
            "geometry": {
                "x": 100,
                "y": 100,
                "text": "Engineering"
            }
        }])
    ],
    0.0,
    False
)

check(
    "Transparent diagram layer",
    [diagram(opacity=0)],
    0.0,
    False
)

check(
    "Transparent graphical object",
    [
        diagram(objects=[
            graphical_object(opacity=0)
        ])
    ],
    0.0,
    False
)

check(
    "No visible fill or stroke",
    [
        diagram(objects=[
            graphical_object(
                fill="none",
                stroke="none"
            )
        ])
    ],
    0.0,
    False
)

check(
    "Zero stroke width",
    [
        diagram(objects=[
            graphical_object(
                strokeWidth=0,
                fill="none"
            )
        ])
    ],
    0.0,
    False
)

check(
    "Permanently zero scale",
    [
        diagram(objects=[
            graphical_object(keyframes=[
                {"at": 0, "scale": 0},
                {"at": 1, "scale": 0}
            ])
        ])
    ],
    0.0,
    False
)

check(
    "Progressive stroke drawing",
    [
        diagram(objects=[
            graphical_object(keyframes=[
                {"at": 0, "draw": 0},
                {"at": 1, "draw": 1}
            ])
        ])
    ],
    1.0,
    True
)

check(
    "Delayed progressive drawing",
    [
        diagram(objects=[
            graphical_object(keyframes=[
                {"at": 0, "draw": 0},
                {"at": 0.4, "draw": 0},
                {"at": 1, "draw": 1}
            ])
        ])
    ],
    0.6,
    False
)

check(
    "Animated opacity",
    [
        diagram(objects=[
            graphical_object(keyframes=[
                {"at": 0, "opacity": 0},
                {"at": 0.2, "opacity": 0},
                {"at": 0.4, "opacity": 1},
                {"at": 1, "opacity": 1}
            ])
        ])
    ],
    0.8,
    False
)

check(
    "Fill-only completed drawing",
    [
        diagram(objects=[
            graphical_object(
                fill="#38BDF8",
                stroke="none",
                keyframes=[
                    {"at": 0, "draw": 0},
                    {"at": 0.5, "draw": 1},
                    {"at": 1, "draw": 1}
                ]
            )
        ])
    ],
    0.5,
    False
)

check(
    "Sequential graphical objects",
    [
        diagram(objects=[
            graphical_object(
                id="first",
                startRatio=0,
                endRatio=0.5
            ),
            graphical_object(
                id="second",
                startRatio=0.5,
                endRatio=1
            )
        ])
    ],
    1.0,
    True
)

check(
    "Nested visibility intervals",
    [
        diagram(
            startRatio=0.2,
            endRatio=0.8,
            objects=[
                graphical_object(
                    startRatio=0.25,
                    endRatio=0.75
                )
            ]
        )
    ],
    0.3,
    False
)

check(
    "Empty diagram",
    [diagram(objects=[])],
    0.0,
    False
)

check(
    "Exact coverage threshold",
    [diagram(endRatio=0.9)],
    0.9,
    True
)

check(
    "Below coverage threshold",
    [diagram(endRatio=0.899)],
    0.899,
    False
)

check(
    "Invisible fill-only line",
    [
        diagram(objects=[
            graphical_object(
                type="line",
                geometry={
                    "x1": 10,
                    "y1": 10,
                    "x2": 100,
                    "y2": 100
                },
                stroke="none",
                fill="#38BDF8"
            )
        ])
    ],
    0.0,
    False
)

print("=" * 60)
print(f"TOTAL TESTS PASSED: {passed}/20")
print("ALL NATIVE VISUAL COVERAGE TESTS PASSED")
