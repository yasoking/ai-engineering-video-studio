
import copy
import preflight
import visual_quality
import diagram_quality

from preflight import run_preflight

assert preflight.__file__ == "/tmp/preflight.py"
assert visual_quality.__file__ == "/tmp/visual_quality.py"
assert diagram_quality.__file__ == "/tmp/diagram_quality.py"

print("PREFLIGHT:", preflight.__file__)
print("VISUAL QUALITY:", visual_quality.__file__)
print("DIAGRAM QUALITY:", diagram_quality.__file__)

BASE = {
    "schemaVersion": "2.0",
    "videoTitle": "Engineering Integration Test",
    "language": "en",
    "voice": "en-US-GuyNeural",
    "durationMinutes": 1,
    "quality": "professional",
    "resolution": {
        "width": 1280,
        "height": 720,
        "fps": 30
    },
    "sources": [],
    "scenes": [
        {
            "sceneId": "S001",
            "title": "Engineering Diagram",
            "narration": (
                "This engineering diagram demonstrates "
                "the rotation of a mechanical component."
            ),
            "sourceIds": [],
            "assets": [],
            "layers": [
                {
                    "id": "D001",
                    "type": "diagram",
                    "x": 100,
                    "y": 100,
                    "width": 1000,
                    "height": 500,
                    "startRatio": 0,
                    "endRatio": 1,
                    "viewBoxWidth": 1000,
                    "viewBoxHeight": 500,
                    "objects": [
                        {
                            "id": "shaft",
                            "type": "line",
                            "geometry": {
                                "x1": 500,
                                "y1": 250,
                                "x2": 700,
                                "y2": 250
                            },
                            "stroke": "#38BDF8",
                            "strokeWidth": 12,
                            "pivotX": 500,
                            "pivotY": 250,
                            "keyframes": [
                                {
                                    "at": 0,
                                    "rotation": 0
                                },
                                {
                                    "at": 1,
                                    "rotation": 720
                                }
                            ]
                        }
                    ]
                }
            ]
        }
    ]
}

passed = 0


def check(name, modify, expected, error_text=None):
    global passed

    production = copy.deepcopy(BASE)

    scene = production["scenes"][0]
    layer = scene["layers"][0]
    obj = layer["objects"][0]

    modify(production, scene, layer, obj)

    result = run_preflight(production)

    assert result["success"] == expected, (
        name, result
    )

    if error_text:
        assert any(
            error_text.lower()
            in error["message"].lower()
            for error in result["errors"]
        ), (name, result)

    passed += 1

    print(
        f"{name}: "
        f"status={result['preflightStatus']}, "
        f"errors={result['totalErrors']}, "
        "test=PASS"
    )


check(
    "Valid professional diagram",
    lambda p, s, l, o: None,
    True
)

check(
    "Diagram exceeds canvas width",
    lambda p, s, l, o: l.update(width=2000),
    False,
    "exceeds canvas width"
)

check(
    "Diagram exceeds canvas height",
    lambda p, s, l, o: l.update(height=1000),
    False,
    "exceeds canvas height"
)

check(
    "Duplicate object identifier",
    lambda p, s, l, o: l["objects"].append(
        copy.deepcopy(o)
    ),
    False,
    "Duplicate diagram object ID"
)

check(
    "Incorrect keyframe ordering",
    lambda p, s, l, o: o.update(
        keyframes=[
            {"at": 0.8, "rotation": 0},
            {"at": 0.2, "rotation": 720}
        ]
    ),
    False,
    "strictly increasing"
)

check(
    "Invalid object visibility interval",
    lambda p, s, l, o: o.update(
        startRatio=0.8,
        endRatio=0.2
    ),
    False,
    "Invalid object visibility interval"
)

check(
    "Zero-length graphical line",
    lambda p, s, l, o: o["geometry"].update(
        x2=500,
        y2=250
    ),
    False,
    "nonzero length"
)

check(
    "Insufficient professional coverage",
    lambda p, s, l, o: l.update(endRatio=0.5),
    False,
    "Visual coverage"
)

check(
    "Invisible diagram",
    lambda p, s, l, o: l.update(opacity=0),
    False,
    "no valid visual"
)

check(
    "Permanently invisible object",
    lambda p, s, l, o: o.update(opacity=0),
    False,
    "no valid visual"
)


def text_only(p, s, l, o):
    l["objects"] = [
        {
            "id": "text-1",
            "type": "text",
            "geometry": {
                "x": 100,
                "y": 100,
                "text": "Engineering"
            }
        }
    ]


check(
    "Text-only professional diagram",
    text_only,
    False,
    "no valid visual"
)


def draft_coverage(p, s, l, o):
    p["quality"] = "draft"
    l["endRatio"] = 0.5


check(
    "Draft profile coverage compatibility",
    draft_coverage,
    True
)


def arabic_unmarked(p, s, l, o):
    p["language"] = "ar"
    p["voice"] = "ar-SA-HamedNeural"
    s["narration"] = (
        "يعتمد معامل الرفع على زاوية الهجوم"
    )


check(
    "Arabic narration without Tashkeel",
    arabic_unmarked,
    False
)


def arabic_marked(p, s, l, o):
    p["language"] = "ar"
    p["voice"] = "ar-SA-HamedNeural"
    s["narration"] = (
        "يَعْتَمِدُ مُعَامِلُ الرَّفْعِ "
        "عَلَى زَاوِيَةِ الْهُجُومِ "
        "وَشَكْلِ الْمَقْطَعِ الْهَوَائِيِّ."
    )


check(
    "Arabic narration with Tashkeel",
    arabic_marked,
    True
)

assert passed == 14

print("=" * 60)
print(f"TOTAL TESTS PASSED: {passed}/14")
print("ALL PREFLIGHT INTEGRATION TESTS PASSED")
