import os
import json
import math

from pathlib import Path
from manim import *


config.background_opacity = 0.0


COLORS = {
    "white": "#F8FAFC",
    "blue": "#38BDF8",
    "green": "#4ADE80",
    "orange": "#FB923C",
    "yellow": "#FACC15",
    "red": "#F87171"
}


class GraphAsset(Scene):

    def construct(self):

        input_path = os.environ.get("MANIM_ASSET_INPUT")

        if not input_path:
            raise ValueError("MANIM_ASSET_INPUT is missing")

        data = json.loads(
            Path(input_path).read_text(encoding="utf-8")
        )

        graph = data["graph"]

        fps = int(data["resolution"]["fps"])

        total_frames = math.ceil(
            data["animation"]["durationSeconds"] * fps
        )

        self.camera.background_opacity = 0.0

        font = (
            "Noto Sans Arabic"
            if data.get("language") == "ar"
            else "Noto Sans"
        )

        frame_width = config.frame_width
        frame_height = config.frame_height

        x_range = graph["xRange"]
        y_range = graph["yRange"]

        axes = Axes(
            x_range=x_range,
            y_range=y_range,
            x_length=frame_width * 0.72,
            y_length=frame_height * 0.60,
            axis_config={
                "color": "#CBD5E1",
                "stroke_width": 2,
                "include_numbers": True,
                "font_size": 22,
                "include_tip": False
            }
        )

        x_label = Text(
            graph.get("xLabel", "X"),
            font=font,
            font_size=28,
            color=COLORS["white"]
        )

        y_label = Text(
            graph.get("yLabel", "Y"),
            font=font,
            font_size=28,
            color=COLORS["white"]
        )

        x_label.next_to(axes, DOWN, buff=0.35)
        y_label.next_to(axes, UP, buff=0.25)

        grid = VGroup()

        if graph.get("showGrid", True):

            for x in np.arange(
                x_range[0],
                x_range[1] + x_range[2] * 0.01,
                x_range[2]
            ):

                grid.add(
                    Line(
                        axes.c2p(x, y_range[0]),
                        axes.c2p(x, y_range[1]),
                        color="#64748B",
                        stroke_width=1,
                        stroke_opacity=0.25
                    )
                )

            for y in np.arange(
                y_range[0],
                y_range[1] + y_range[2] * 0.01,
                y_range[2]
            ):

                grid.add(
                    Line(
                        axes.c2p(x_range[0], y),
                        axes.c2p(x_range[1], y),
                        color="#64748B",
                        stroke_width=1,
                        stroke_opacity=0.25
                    )
                )

        curves = VGroup()
        legend = VGroup()

        for curve_data in graph["curves"]:

            color = COLORS[curve_data.get("color", "blue")]

            points = curve_data["points"]

            curve = VMobject(
                color=color,
                stroke_width=curve_data.get("strokeWidth", 4)
            )

            curve.set_points_as_corners([
                axes.c2p(x, y)
                for x, y in points
            ])

            curves.add(curve)

            name = curve_data.get("label", "")

            if name:

                sample = Line(
                    LEFT * 0.18,
                    RIGHT * 0.18,
                    color=color,
                    stroke_width=4
                )

                label = Text(
                    name,
                    font=font,
                    font_size=22,
                    color=COLORS["white"]
                )

                entry = VGroup(sample, label)

                entry.arrange(RIGHT, buff=0.12)

                legend.add(entry)

        if len(legend) > 0:

            legend.arrange(
                DOWN,
                aligned_edge=LEFT,
                buff=0.15
            )

            legend.next_to(
                y_label,
                UP,
                buff=0.25
            )

        markers = VGroup()

        for marker_data in graph.get("markers", []):

            x = marker_data["x"]
            y = marker_data["y"]

            color = COLORS[
                marker_data.get("color", "red")
            ]

            point = axes.c2p(x, y)

            dot = Dot(
                point,
                radius=0.07,
                color=color
            )

            marker = VGroup(dot)

            if marker_data.get("showVerticalLine", False):

                reference = DashedLine(
                    axes.c2p(x, y_range[0]),
                    point,
                    color=color,
                    stroke_width=2
                )

                marker.add(reference)

            if marker_data.get("label"):

                label = Text(
                    marker_data["label"],
                    font=font,
                    font_size=22,
                    color=color
                )

                label.next_to(dot, UP, buff=0.15)

                marker.add(label)

            markers.add(marker)

        layout = VGroup(
            grid,
            axes,
            x_label,
            y_label,
            curves,
            legend,
            markers
        )

        if layout.width > frame_width * 0.92:

            layout.scale_to_fit_width(
                frame_width * 0.92
            )

        if layout.height > frame_height * 0.90:

            layout.scale_to_fit_height(
                frame_height * 0.90
            )

        layout.move_to(ORIGIN)

        axes_frames = max(
            1,
            round(total_frames * 0.15)
        )

        curve_frames = max(
            1,
            round(total_frames * 0.45)
        )

        marker_frames = (
            max(1, round(total_frames * 0.10))
            if len(markers) > 0
            else 0
        )

        hold_frames = (
            total_frames
            - axes_frames
            - curve_frames
            - marker_frames
        )

        if hold_frames < 0:
            raise ValueError("Insufficient graph duration")

        intro = [
            Create(axes),
            FadeIn(x_label),
            FadeIn(y_label)
        ]

        if len(grid) > 0:
            intro.append(FadeIn(grid))

        self.play(
            *intro,
            run_time=axes_frames / fps
        )

        curve_animations = [
            Create(curve)
            for curve in curves
        ]

        if len(legend) > 0:
            curve_animations.append(FadeIn(legend))

        self.play(
            *curve_animations,
            run_time=curve_frames / fps
        )

        if marker_frames > 0:

            self.play(
                FadeIn(markers),
                run_time=marker_frames / fps
            )

        if hold_frames > 0:

            self.wait(hold_frames / fps)