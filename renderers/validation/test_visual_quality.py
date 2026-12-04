
from visual_quality import analyze_visual_coverage


def layer(start, end, opacity=1):
    return {
        "type": "asset",
        "assetId": "A001",
        "startRatio": start,
        "endRatio": end,
        "opacity": opacity,
        "width": 1000,
        "height": 600
    }


def test(name, layers, expected, coverage):

    scene = {
        "assets": [{"assetId": "A001"}],
        "layers": layers
    }

    result = analyze_visual_coverage(scene)

    passed = (
        result["passed"] == expected
        and abs(
            result["visualCoverage"] - coverage
        ) < 0.00001
    )

    print(
        f"{name}: "
        f"coverage={result['visualCoverage']:.1%}, "
        f"maxGap={result['maxGapRatio']:.1%}, "
        f"test={'PASS' if passed else 'FAIL'}"
    )

    return passed


results = [

    test("No assets", [], False, 0),

    test(
        "Text-only scene",
        [{"type": "text"}],
        False, 0
    ),

    test(
        "Poor coverage",
        [layer(0, 0.2)],
        False, 0.2
    ),

    test(
        "Complete coverage",
        [layer(0, 1)],
        True, 1
    ),

    test(
        "Overlapping intervals",
        [layer(0, 0.6), layer(0.4, 0.8)],
        False, 0.8
    ),

    test(
        "Sequential intervals",
        [layer(0, 0.5), layer(0.5, 1)],
        True, 1
    ),

    test(
        "Exact threshold",
        [layer(0, 0.9)],
        True, 0.9
    ),

    test(
        "Invisible asset",
        [layer(0, 1, opacity=0)],
        False, 0
    ),

    test(
        "Internal gap",
        [layer(0, 0.4), layer(0.6, 1)],
        False, 0.8
    ),

    test(
        "Duplicate overlapping assets",
        [layer(0, 1), layer(0, 1)],
        True, 1
    )
]

print("=" * 50)
print(f"TESTS PASSED: {sum(results)}/{len(results)}")

if not all(results):
    raise SystemExit(1)

print("ALL VISUAL COVERAGE TESTS PASSED")
