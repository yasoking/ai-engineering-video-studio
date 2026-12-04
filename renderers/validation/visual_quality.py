
import math

MIN_VISUAL_COVERAGE = 0.90

GRAPHICAL_PRIMITIVES = {
    "rect",
    "circle",
    "ellipse",
    "line",
    "polygon",
    "polyline",
    "path"
}


def merge_intervals(intervals):
    merged = []

    for start, end in sorted(intervals, key=lambda interval: (interval[0], interval[1])):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(
                merged[-1][1], end
            )

    return merged


def valid_interval(start, end):
    return (
        isinstance(start, (int, float))
        and isinstance(end, (int, float))
        and math.isfinite(start)
        and math.isfinite(end)
        and 0 <= start < end <= 1
    )


def apply_easing(value, easing):
    if easing == "easeIn":
        return value ** 2

    if easing == "easeOut":
        return 1 - (1 - value) ** 2

    if easing == "easeInOut":
        if value < 0.5:
            return 2 * value ** 2

        return 1 - (-2 * value + 2) ** 2 / 2

    return value


def animated_value(keyframes, property_name, progress):
    points = sorted(
        (
            k for k in keyframes
            if isinstance(
                k.get(property_name), (int, float)
            )
            and math.isfinite(k[property_name])
        ),
        key=lambda k: k["at"]
    )

    if not points:
        return 1.0

    if progress <= points[0]["at"]:
        return points[0][property_name]

    if progress >= points[-1]["at"]:
        return points[-1][property_name]

    for a, b in zip(points, points[1:]):
        if a["at"] <= progress <= b["at"]:
            if b["at"] <= a["at"]:
                continue

            t = (
                (progress - a["at"])
                / (b["at"] - a["at"])
            )

            t = apply_easing(
                t, b.get("easing", "linear")
            )

            return (
                a[property_name]
                + t * (
                    b[property_name]
                    - a[property_name]
                )
            )

    return 1.0


def object_visible(obj, progress):
    if obj.get("type") not in GRAPHICAL_PRIMITIVES:
        return False

    if obj.get("opacity", 1) <= 0:
        return False

    keyframes = obj.get("keyframes", [])

    opacity = animated_value(
        keyframes, "opacity", progress
    )

    scale = animated_value(
        keyframes, "scale", progress
    )

    draw = animated_value(
        keyframes, "draw", progress
    )

    if opacity <= 0 or scale <= 0 or draw <= 0:
        return False

    stroke_visible = (
        obj.get("stroke", "#38BDF8") != "none"
        and obj.get("strokeWidth", 3) > 0
    )

    fill_visible = (
        obj.get("type") != "line"
        and obj.get("fill", "none") != "none"
        and draw >= 1
    )

    return stroke_visible or fill_visible


def diagram_intervals(layer):
    layer_start = layer.get("startRatio", 0)
    layer_end = layer.get("endRatio", 1)

    if not valid_interval(layer_start, layer_end):
        return []

    layer_duration = layer_end - layer_start

    intervals = []

    for obj in layer.get("objects", []):
        if obj.get("type") not in GRAPHICAL_PRIMITIVES:
            continue

        if obj.get("opacity", 1) <= 0:
            continue

        object_start = obj.get("startRatio", 0)
        object_end = obj.get("endRatio", 1)

        if not valid_interval(object_start, object_end):
            continue

        object_duration = object_end - object_start

        boundaries = {0.0, 1.0}

        for keyframe in obj.get("keyframes", []):
            at = keyframe.get("at")

            if (
                isinstance(at, (int, float))
                and math.isfinite(at)
                and 0 <= at <= 1
            ):
                boundaries.add(float(at))

        boundaries = sorted(boundaries)

        for a, b in zip(boundaries, boundaries[1:]):
            midpoint = (a + b) / 2

            if not object_visible(obj, midpoint):
                continue

            start = layer_start + layer_duration * (
                object_start + object_duration * a
            )

            end = layer_start + layer_duration * (
                object_start + object_duration * b
            )

            intervals.append((start, end))

    return merge_intervals(intervals)


def analyze_visual_coverage(scene):
    assets = {
        asset["assetId"]: asset
        for asset in scene.get("assets", [])
    }

    intervals = []

    valid_assets = 0
    valid_diagrams = 0
    ignored_assets = 0
    ignored_diagrams = 0

    for layer in scene.get("layers", []):
        layer_type = layer.get("type")

        if layer_type not in ("asset", "diagram"):
            continue

        start = layer.get("startRatio", 0)
        end = layer.get("endRatio", 1)

        valid = (
            layer.get("opacity", 1) > 0
            and layer.get("width", 0) > 0
            and layer.get("height", 0) > 0
            and valid_interval(start, end)
        )

        if layer_type == "asset":
            if (
                not valid
                or layer.get("assetId") not in assets
            ):
                ignored_assets += 1
                continue

            intervals.append((start, end))
            valid_assets += 1

        elif layer_type == "diagram":
            if not valid:
                ignored_diagrams += 1
                continue

            visible = diagram_intervals(layer)

            if not visible:
                ignored_diagrams += 1
                continue

            intervals.extend(visible)
            valid_diagrams += 1

    merged = merge_intervals(intervals)

    coverage = sum(
        end - start for start, end in merged
    )

    coverage = min(1.0, max(0.0, coverage))

    gaps = []
    cursor = 0.0

    for start, end in merged:
        if start > cursor:
            gaps.append([cursor, start])

        cursor = max(cursor, end)

    if cursor < 1.0:
        gaps.append([cursor, 1.0])

    max_gap = max(
        (end - start for start, end in gaps),
        default=0.0
    )

    errors = []
    warnings = []

    if valid_assets + valid_diagrams == 0:
        errors.append(
            "Scene has no valid visual asset "
            "or native diagram layers."
        )

    if coverage + 1e-9 < MIN_VISUAL_COVERAGE:
        errors.append(
            f"Visual coverage {coverage:.1%} "
            f"is below {MIN_VISUAL_COVERAGE:.0%}."
        )

    if ignored_assets:
        warnings.append(
            f"{ignored_assets} invalid or invisible "
            "visual asset layers were ignored."
        )

    if ignored_diagrams:
        warnings.append(
            f"{ignored_diagrams} invalid, invisible "
            "or text-only diagram layers were ignored."
        )

    return {
        "passed": not errors,
        "visualCoverage": round(coverage, 6),
        "uncoveredRatio": round(1 - coverage, 6),
        "maxGapRatio": round(max_gap, 6),
        "validAssetLayers": valid_assets,
        "ignoredAssetLayers": ignored_assets,
        "validDiagramLayers": valid_diagrams,
        "ignoredDiagramLayers": ignored_diagrams,
        "coveredIntervals": merged,
        "uncoveredIntervals": gaps,
        "errors": errors,
        "warnings": warnings
    }
