import os
import json
import math

from pathlib import Path
from manim import *


config.background_opacity = 0.0


ALLOWED_COLORS = {
    "white": "#F8FAFC",
    "blue": "#38BDF8",
    "green": "#4ADE80",
    "orange": "#FB923C",
    "yellow": "#FACC15",
    "red": "#F87171"
}


class EquationAsset(Scene):
    @staticmethod
    def frame_time(frames, fps):
        if frames < 1 or fps <= 0:
            raise ValueError("Invalid frame timing")

        return math.nextafter(
            frames / fps,
            0.0
        )
    def construct(self):

        input_path = os.environ.get("MANIM_ASSET_INPUT")

        if not input_path:
            raise ValueError("MANIM_ASSET_INPUT is missing")

        data = json.loads(
            Path(input_path).read_text(encoding="utf-8")
        )

        equations = data["equations"]

        resolution = data["resolution"]

        animation = data["animation"]

        fps = int(resolution["fps"])

        duration = float(animation["durationSeconds"])

        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid animation duration")

        total_frames = math.ceil(duration * fps)

        if not isinstance(equations, list):
            raise ValueError("Equations must be a list")

        if not 1 <= len(equations) <= 10:
            raise ValueError("Provide 1 to 10 equations")

        base_frames, remainder = divmod(
            total_frames,
            len(equations)
        )

        if base_frames < 4:
            raise ValueError("Insufficient animation frames")

        language = data.get("language", "en")

        font = (
            "Noto Sans Arabic"
            if language == "ar"
            else "Noto Sans"
        )

        self.camera.background_opacity = 0.0

        frame_width = config.frame_width
        frame_height = config.frame_height

        previous_group = None

        for index, equation_data in enumerate(equations):

            latex = equation_data["latex"]

            color = ALLOWED_COLORS.get(
                equation_data.get("color", "white"),
                ALLOWED_COLORS["white"]
            )

            font_size = equation_data.get(
                "fontSize",
                90
            )

            equation = MathTex(
                latex,
                font_size=font_size,
                color=color
            )

            highlights = equation_data.get(
                "highlights",
                []
            )

            for highlight in highlights:

                highlight_color = ALLOWED_COLORS.get(
                    highlight["color"],
                    ALLOWED_COLORS["blue"]
                )

                equation.set_color_by_tex(
                    highlight["tex"],
                    highlight_color
                )

            group = VGroup(equation)

            explanation = equation_data.get(
                "explanation",
                ""
            )

            if explanation:

                description = Text(
                    explanation,
                    font=font,
                    font_size=32,
                    color="#CBD5E1"
                )

                description.next_to(
                    equation,
                    DOWN,
                    buff=0.4
                )

                group.add(description)

            max_width = frame_width * 0.88
            max_height = frame_height * 0.75

            if group.width > max_width:
                group.scale_to_fit_width(max_width)

            if group.height > max_height:
                group.scale_to_fit_height(max_height)

            group.move_to(ORIGIN)

            scene_frames = base_frames + (
                1 if index < remainder else 0
            )

            transition_frames = max(
                1,
                min(
                    round(fps * 0.7),
                    scene_frames // 3
                )
            )

            hold_frames = (
                scene_frames - transition_frames
            )

            transition = equation_data.get(
                "transition",
                "transform"
            )

            if previous_group is None:

                if transition == "write":

                    self.play(
                        Write(group),
                        run_time=transition_frames / fps
                    )

                else:

                    self.play(
                        FadeIn(group),
                        run_time=transition_frames / fps
                    )

            elif transition == "transform":

                self.play(
                    ReplacementTransform(
                        previous_group,
                        group
                    ),
                    run_time=transition_frames / fps
                )

            else:

                self.play(
                    FadeOut(previous_group),
                    FadeIn(group),
                    run_time=transition_frames / fps
                )

            if hold_frames > 0:

                self.wait(
                    hold_frames / fps
                )

            previous_group = group