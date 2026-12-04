
import copy
import json

from preflight import run_preflight


ARABIC_VALID = (
    "\u064a\u064e\u0639\u0652\u062a\u064e\u0645\u0650\u062f\u064f "
    "\u0645\u064f\u0639\u064e\u0627\u0645\u0650\u0644\u064f "
    "\u0627\u0644\u0631\u0651\u064e\u0641\u0652\u0639\u0650 "
    "\u0639\u064e\u0644\u064e\u0649 "
    "\u0632\u064e\u0627\u0648\u0650\u064a\u064e\u0629\u0650 "
    "\u0627\u0644\u0652\u0647\u064f\u062c\u064f\u0648\u0645\u0650."
)

ARABIC_INVALID = (
    "\u064a\u0639\u062a\u0645\u062f "
    "\u0645\u0639\u0627\u0645\u0644 "
    "\u0627\u0644\u0631\u0641\u0639 "
    "\u0639\u0644\u0649 "
    "\u0632\u0627\u0648\u064a\u0629 "
    "\u0627\u0644\u0647\u062c\u0648\u0645."
)

BASE = {
    "schemaVersion": "2.0",
    "videoTitle": "Regression Test",
    "language": "ar",
    "voice": "ar-SA-HamedNeural",
    "durationMinutes": 1,
	"quality": "draft",
    "resolution": {
        "width": 1920,
        "height": 1080,
        "fps": 30
    },
    "sources": [],
    "scenes": [
        {
            "sceneId": "S001",
            "title": "Test Scene",
            "narration": ARABIC_VALID,
            "sourceIds": [],
            "background": {},
            "assets": [],
            "layers": []
        }
    ]
}


def test_case(name, language, narration, expected):

    production = copy.deepcopy(BASE)

    production["language"] = language

    production["voice"] = (
        "ar-SA-HamedNeural"
        if language == "ar"
        else "en-US-GuyNeural"
    )

    production["scenes"][0]["narration"] = narration

    result = run_preflight(production)

    actual = result["success"]

    print(json.dumps({
        "test": name,
        "expected": expected,
        "actual": actual,
        "testPassed": actual == expected,
        "errors": result["errors"],
        "warnings": result["warnings"]
    }, indent=2, ensure_ascii=True))

    return actual == expected


results = [
    test_case(
        "Fully diacritized Arabic",
        "ar",
        ARABIC_VALID,
        True
    ),
    test_case(
        "Arabic without diacritics",
        "ar",
        ARABIC_INVALID,
        False
    ),
    test_case(
        "Partially diacritized Arabic",
        "ar",
        ARABIC_VALID + " " + ARABIC_INVALID,
        False
    ),
    test_case(
        "English narration",
        "en",
        "Lift depends on the angle of attack.",
        True
    ),
    test_case(
        "Arabic production with English-only narration",
        "ar",
        "Lift depends on the angle of attack.",
        False
    )
]

print("=" * 50)
print(f"TESTS PASSED: {sum(results)}/{len(results)}")

if not all(results):
    raise SystemExit(1)

print("ALL REGRESSION TESTS PASSED")
