import os
import json
import math

from pathlib import Path

from manim import *


BACKGROUND = "#0B1424"
TEXT_COLOR = "#F8FAFC"
ACCENT = "#38BDF8"
MUTED = "#94A3B8"

ALLOWED_COLORS = {
    "white": "#F8FAFC",
    "blue": "#38BDF8",
    "green": "#4ADE80",
    "orange": "#FB923C",
    "yellow": "#FACC15",
    "red": "#F87171"
}


class EquationScene(Scene):

    def construct(self):

        input_path = os.environ.get(
            "MANIM_SCENE_INPUT"
        )

        if not input_path:
            raise ValueError(
                "MANIM_SCENE_INPUT is missing"
            )

        data = json.loads(
            Path(input_path).read_text(
                encoding="utf-8"
            )
        )

        language = data.get("language", "en")

        title = data.get(
            "title",
            "Engineering Equations"
        )

        visual_data = data.get("visualData", {})

        equations = visual_data.get("equations", [])

        if not isinstance(equations, list):
            raise ValueError("Equations must be a list")

        if not 1 <= len(equations) <= 10:
            raise ValueError(
                "Provide between 1 and 10 equations"
            )

        fps = int(data["resolution"]["fps"])

        total_frames = int(
            data["timing"]["totalFrames"]
        )

        duration = total_frames / fps

        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid scene duration")

        self.camera.background_color = BACKGROUND

        is_arabic = language == "ar"

        font = (
            "Noto Sans Arabic"
            if is_arabic
            else "Noto Sans"
        )

        header_text = (
            "الهندسة والرياضيات"
            if is_arabic
            else "ENGINEERING / MATHEMATICS"
        )

        header = Text(
            header_text,
            font=font,
            font_size=20,
            color=ACCENT
        )

        header.to_corner(UL, buff=0.4)

        title_object = Text(
            title,
            font=font,
            font_size=38,
            color=TEXT_COLOR
        )

        if title_object.width > 12.5:
            title_object.scale_to_fit_width(12.5)

        title_object.to_edge(UP, buff=0.85)

        separator = Line(
            LEFT * 6.5,
            RIGHT * 6.5,
            color=MUTED,
            stroke_width=1
        )

        separator.next_to(
            title_object,
            DOWN,
            buff=0.25
        )

        self.add(header, title_object, separator)

        # Allocate integer frames to each equation.
        base_frames, remainder = divmod(
            total_frames,
            len(equations)
        )

        if base_frames < 4:
            raise ValueError(
                "Scene is too short for its equations"
            )

        for index, equation_data in enumerate(equations):

            latex = equation_data["latex"]

            color_name = equation_data.get(
                "color",
                "white"
            )

            color = ALLOWED_COLORS.get(
                color_name,
                TEXT_COLOR
            )

            explanation = equation_data.get(
                "explanation",
                ""
            )

            equation = MathTex(
                latex,
                font_size=72,
                color=color
            )

            if equation.width > 12:
                equation.scale_to_fit_width(12)

            if equation.height > 2.8:
                equation.scale_to_fit_height(2.8)

            equation.move_to(UP * 0.15)

            group = VGroup(equation)

            if explanation:

                description = Text(
                    explanation,
                    font=font,
                    font_size=28,
                    color=MUTED
                )

                if description.width > 12:
                    description.scale_to_fit_width(12)

                description.next_to(
                    equation,
                    DOWN,
                    buff=0.6
                )

                group.add(description)

            scene_frames = base_frames + (
                1 if index < remainder else 0
            )

            fade_frames = max(
                1,
                min(
                    round(fps * 0.6),
                    scene_frames // 4
                )
            )

            is_last = index == len(equations) - 1

            exit_frames = (
                0 if is_last else fade_frames
            )

            hold_frames = (
                scene_frames
                - fade_frames
                - exit_frames
            )

            self.play(
                FadeIn(group, shift=UP * 0.15),
                run_time=fade_frames / fps
            )

            if hold_frames > 0:
                self.wait(hold_frames / fps)

            if exit_frames > 0:
                self.play(
                    FadeOut(group),
                    run_time=exit_frames / fps
                )