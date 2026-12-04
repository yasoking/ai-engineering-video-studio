import math


ALLOWED_COLORS = {
    "white", "blue", "green",
    "orange", "yellow", "red"
}


def validate_number(value, name):

    if type(value) not in (int, float):
        raise ValueError(f"{name} must be numeric")

    if abs(value) > 1_000_000_000:
        raise ValueError(f"{name} exceeds numeric limits")

    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")

    return value


def validate_text(value, name, max_length=100):

    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")

    if len(value) > max_length:
        raise ValueError(f"{name} is too long")


def validate_color(value, name):

    if not isinstance(value, str):
        raise ValueError(f"Invalid {name}")

    if value not in ALLOWED_COLORS:
        raise ValueError(f"Invalid {name}")


def validate_range(value, name):

    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(
            f"{name} must contain minimum, maximum and step"
        )

    minimum, maximum, step = [
        validate_number(v, name)
        for v in value
    ]

    if maximum <= minimum:
        raise ValueError(f"Invalid {name} bounds")

    if step <= 0:
        raise ValueError(f"{name} step must be positive")

    span = maximum - minimum

    if step < span / 40:
        raise ValueError(f"{name} has too many intervals")

    if step > span:
        raise ValueError(f"{name} step is too large")

    return minimum, maximum


def validate_graph(data):

    graph = data.get("graph")

    if not isinstance(graph, dict):
        raise ValueError("Invalid graph object")

    x_min, x_max = validate_range(
        graph.get("xRange"),
        "xRange"
    )

    y_min, y_max = validate_range(
        graph.get("yRange"),
        "yRange"
    )

    validate_text(
        graph.get("xLabel", "X"),
        "xLabel"
    )

    validate_text(
        graph.get("yLabel", "Y"),
        "yLabel"
    )

    if type(graph.get("showGrid", True)) is not bool:
        raise ValueError("showGrid must be boolean")

    curves = graph.get("curves")

    if (
        not isinstance(curves, list)
        or not 1 <= len(curves) <= 6
    ):
        raise ValueError("Provide 1 to 6 curves")

    total_points = 0

    for index, curve in enumerate(curves):

        if not isinstance(curve, dict):
            raise ValueError("Invalid curve object")

        validate_text(
            curve.get("label", ""),
            f"Curve {index} label"
        )

        validate_color(
            curve.get("color", "blue"),
            f"Curve {index} color"
        )

        stroke_width = validate_number(
            curve.get("strokeWidth", 4),
            "strokeWidth"
        )

        if not 1 <= stroke_width <= 12:
            raise ValueError("Invalid stroke width")

        points = curve.get("points")

        if (
            not isinstance(points, list)
            or not 2 <= len(points) <= 2000
        ):
            raise ValueError(
                "Each curve requires 2 to 2000 points"
            )

        total_points += len(points)

        if total_points > 6000:
            raise ValueError("Too many graph points")

        for point in points:

            if (
                not isinstance(point, list)
                or len(point) != 2
            ):
                raise ValueError("Invalid coordinate pair")

            x = validate_number(point[0], "Point X")
            y = validate_number(point[1], "Point Y")

            if not x_min <= x <= x_max:
                raise ValueError("Point outside X range")

            if not y_min <= y <= y_max:
                raise ValueError("Point outside Y range")

    markers = graph.get("markers", [])

    if (
        not isinstance(markers, list)
        or len(markers) > 12
    ):
        raise ValueError("Maximum 12 markers")

    for marker in markers:

        if not isinstance(marker, dict):
            raise ValueError("Invalid marker object")

        x = validate_number(
            marker.get("x"),
            "Marker X"
        )

        y = validate_number(
            marker.get("y"),
            "Marker Y"
        )

        if not x_min <= x <= x_max:
            raise ValueError("Marker outside X range")

        if not y_min <= y <= y_max:
            raise ValueError("Marker outside Y range")

        validate_text(
            marker.get("label", ""),
            "Marker label"
        )

        validate_color(
            marker.get("color", "red"),
            "Marker color"
        )

        if type(
            marker.get("showVerticalLine", False)
        ) is not bool:
            raise ValueError(
                "showVerticalLine must be boolean"
            )

    return {
        "curveCount": len(curves),
        "pointCount": total_points,
        "markerCount": len(markers),
        "valid": True
    }