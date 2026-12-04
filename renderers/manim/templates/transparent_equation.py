
from manim import *

config.background_opacity = 0.0


class TransparentEquation(Scene):

    def construct(self):

        equation = MathTex(
            r"L=\frac{1}{2}\rho V^2SC_L",
            font_size=90,
            color=WHITE
        )

        equation.set_color_by_tex(
            "V^2", "#00D9FF"
        )

        relation = MathTex(
            r"L\propto V^2",
            font_size=85,
            color="#FFD329"
        )

        result = MathTex(
            r"V_2=2V_1\Rightarrow L_2=4L_1",
            font_size=65,
            color="#00D9FF"
        )

        self.play(
            Write(equation),
            run_time=1
        )

        self.wait(1)

        self.play(
            ReplacementTransform(
                equation, relation
            ),
            run_time=1
        )

        self.wait(1)

        self.play(
            ReplacementTransform(
                relation, result
            ),
            run_time=1
        )

        self.wait(1)
