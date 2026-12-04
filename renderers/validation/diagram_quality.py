
def validate_diagram(layer, canvas_width, canvas_height):
    errors = []
    warnings = []

    def check(condition, path, message):
        if not condition:
            errors.append({
                "path": path,
                "message": message
            })

    x = layer["x"]
    y = layer["y"]
    width = layer["width"]
    height = layer["height"]

    check(
        x >= 0 and y >= 0,
        "",
        "Diagram position must be inside the canvas."
    )

    check(
        width > 0 and height > 0,
        "",
        "Diagram dimensions must be positive."
    )

    check(
        x + width <= canvas_width,
        ".width",
        "Diagram exceeds canvas width."
    )

    check(
        y + height <= canvas_height,
        ".height",
        "Diagram exceeds canvas height."
    )

    check(
        layer["startRatio"] < layer["endRatio"],
        ".endRatio",
        "Layer endRatio must exceed startRatio."
    )

    seen_ids = set()

    for index, obj in enumerate(layer["objects"]):
        p = f".objects[{index}]"

        object_id = obj["id"]
        primitive = obj["type"]
        geometry = obj["geometry"]

        check(
            object_id not in seen_ids,
            p + ".id",
            f"Duplicate diagram object ID: {object_id}"
        )

        seen_ids.add(object_id)

        start = obj.get("startRatio", 0)
        end = obj.get("endRatio", 1)

        check(
            0 <= start < end <= 1,
            p + ".endRatio",
            "Invalid object visibility interval."
        )

        if primitive == "line":
            check(
                (
                    geometry["x1"],
                    geometry["y1"]
                ) != (
                    geometry["x2"],
                    geometry["y2"]
                ),
                p + ".geometry",
                "Line must have nonzero length."
            )

        if primitive in ("polygon", "polyline"):
            points = geometry["points"]

            unique_points = {
                tuple(point) for point in points
            }

            minimum = 3 if primitive == "polygon" else 2

            check(
                len(unique_points) >= minimum,
                p + ".geometry.points",
                "Insufficient distinct points."
            )

        previous_time = -1

        for k, keyframe in enumerate(
            obj.get("keyframes", [])
        ):
            kp = f"{p}.keyframes[{k}]"
            at = keyframe["at"]

            check(
                at > previous_time,
                kp + ".at",
                "Keyframe times must be strictly increasing."
            )

            previous_time = at

        if obj.get("opacity", 1) == 0:
            warnings.append({
                "path": p + ".opacity",
                "message": "Object is permanently invisible."
            })

        if primitive == "text":
            if not geometry["text"].strip():
                errors.append({
                    "path": p + ".geometry.text",
                    "message": "Diagram text cannot be empty."
                })

    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "objectCount": len(layer["objects"])
    }
