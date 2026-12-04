import React from "react";

import {
  AbsoluteFill,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  Easing
} from "remotion";

const COLORS = {
  background: "#0B1424",
  grid: "#263B50",
  text: "#F8FAFC",
  muted: "#94A3B8",
  airflow: "#38BDF8",
  lift: "#4ADE80",
  drag: "#FB923C"
};

// Generate a NACA four-digit airfoil.
function generateAirfoil(
  m = 0.02,
  p = 0.4,
  t = 0.12,
  samples = 100
) {
  const upper = [];
  const lower = [];

  for (let i = 0; i <= samples; i++) {
    const beta = Math.PI * i / samples;
    const x = (1 - Math.cos(beta)) / 2;

    const yt = 5 * t * (
      0.2969 * Math.sqrt(x)
      - 0.1260 * x
      - 0.3516 * x ** 2
      + 0.2843 * x ** 3
      - 0.1036 * x ** 4
    );

    let yc;
    let slope;

    if (x < p) {
      yc = m / p ** 2 * (2 * p * x - x ** 2);
      slope = 2 * m / p ** 2 * (p - x);
    } else {
      yc = m / (1 - p) ** 2 * (
        1 - 2 * p + 2 * p * x - x ** 2
      );

      slope = 2 * m / (1 - p) ** 2 * (p - x);
    }

    const theta = Math.atan(slope);

    upper.push([
      x - yt * Math.sin(theta),
      yc + yt * Math.cos(theta)
    ]);

    lower.push([
      x + yt * Math.sin(theta),
      yc - yt * Math.cos(theta)
    ]);
  }

  return [...upper, ...lower.reverse()];
}

const airfoil = generateAirfoil();

function createAirfoilPath() {
  const chord = 850;
  const originX = 535;
  const originY = 570;

  return airfoil.map(([x, y], index) => {
    const px = originX + x * chord;
    const py = originY - y * chord;

    return `${index === 0 ? "M" : "L"} ${px} ${py}`;
  }).join(" ") + " Z";
}

const airfoilPath = createAirfoilPath();

export const EngineeringScene = ({
  title = "Introduction to Airfoils",
  language = "en",
  visualData = {}
}) => {
  const frame = useCurrentFrame();

  const {
    fps,
    durationInFrames
  } = useVideoConfig();

  const isArabic = language === "ar";

  const fadeDuration = Math.max(
    1,
    Math.min(20, Math.floor(durationInFrames / 4))
  );

  const fadeIn = interpolate(
    frame,
    [0, fadeDuration],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic)
    }
  );

  const titleOffset = interpolate(
    fadeIn,
    [0, 1],
    [25, 0]
  );

  const forceStart = Math.floor(durationInFrames * 0.2);
  const forceEnd = Math.max(
    forceStart + 1,
    Math.floor(durationInFrames * 0.45)
  );

  const forceOpacity = interpolate(
    frame,
    [forceStart, forceEnd],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp"
    }
  );

  const flowOffset = -(frame / fps) * 160;

  const labels = {
    lift: isArabic ? "قوة الرفع" : "Lift",
    drag: isArabic ? "قوة السحب" : "Drag",
    header: isArabic
      ? "هندسة الطيران | الديناميكا الهوائية"
      : "AEROSPACE ENGINEERING / AERODYNAMICS",
    footer: isArabic
      ? "تمثيل توضيحي لجريان الهواء"
      : "SCHEMATIC AIRFLOW — NOT CFD"
  };

  const fontFamily = isArabic
    ? '"Noto Sans Arabic", sans-serif'
    : '"Noto Sans", sans-serif';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: COLORS.background,
        fontFamily,
        color: COLORS.text
      }}
    >
      <svg
        viewBox="0 0 1920 1080"
        width="100%"
        height="100%"
      >
        <defs>
          <pattern
            id="grid"
            width="60"
            height="60"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M60 0 H0 V60"
              fill="none"
              stroke={COLORS.grid}
              strokeWidth="1"
            />
          </pattern>

          <linearGradient
            id="airfoilGradient"
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            <stop offset="0%" stopColor="#E2E8F0" />
            <stop offset="100%" stopColor="#6489AD" />
          </linearGradient>

          <marker
            id="liftArrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path
              d="M0 0 L8 4 L0 8 Z"
              fill={COLORS.lift}
            />
          </marker>

          <marker
            id="dragArrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path
              d="M0 0 L8 4 L0 8 Z"
              fill={COLORS.drag}
            />
          </marker>
        </defs>

        <rect
          width="1920"
          height="1080"
          fill="url(#grid)"
          opacity="0.65"
        />

        <g
          opacity={fadeIn}
          transform={`translate(0 ${titleOffset})`}
        >
          <text
            x={isArabic ? 1800 : 100}
            y="100"
            textAnchor={isArabic ? "end" : "start"}
            fontSize="25"
            fill={COLORS.airflow}
          >
            {labels.header}
          </text>

          <text
            x={isArabic ? 1800 : 100}
            y="190"
            textAnchor={isArabic ? "end" : "start"}
            fontSize="64"
            fontWeight="700"
            fill={COLORS.text}
          >
            {title}
          </text>
        </g>

        <g opacity={fadeIn}>
          {Array.from({ length: 5 }, (_, i) => {
            const y = 300 + i * 40;

            return (
              <path
                key={`upper-${i}`}
                d={`M80 ${y}
                    C420 ${y},
                    470 ${y - 70},
                    820 ${y - 70}
                    S1450 ${y}, 1840 ${y}`}
                fill="none"
                stroke={COLORS.airflow}
                strokeWidth="4"
                strokeDasharray="30 18"
                strokeDashoffset={flowOffset}
                opacity="0.7"
              />
            );
          })}

          {Array.from({ length: 5 }, (_, i) => {
            const y = 650 + i * 40;

            return (
              <path
                key={`lower-${i}`}
                d={`M80 ${y}
                    C420 ${y},
                    470 ${y + 30},
                    820 ${y + 30}
                    S1450 ${y}, 1840 ${y}`}
                fill="none"
                stroke={COLORS.airflow}
                strokeWidth="4"
                strokeDasharray="30 18"
                strokeDashoffset={flowOffset}
                opacity="0.7"
              />
            );
          })}

          <path
            d={airfoilPath}
            fill="url(#airfoilGradient)"
            stroke="#E2E8F0"
            strokeWidth="3"
          />

          <g opacity={forceOpacity}>
            <line
              x1="747.5"
              y1="570"
              x2="747.5"
              y2="280"
              stroke={COLORS.lift}
              strokeWidth="7"
              markerEnd="url(#liftArrow)"
            />

            <text
              x="775"
              y="300"
              fontSize="38"
              fontWeight="700"
              fill={COLORS.lift}
            >
              {labels.lift}
            </text>

            <line
              x1="747.5"
              y1="570"
              x2="1080"
              y2="570"
              stroke={COLORS.drag}
              strokeWidth="7"
              markerEnd="url(#dragArrow)"
            />

            <text
              x="1010"
              y="530"
              fontSize="38"
              fontWeight="700"
              fill={COLORS.drag}
            >
              {labels.drag}
            </text>
          </g>
        </g>

        <line
          x1="100"
          y1="975"
          x2="1820"
          y2="975"
          stroke="#334155"
          strokeWidth="2"
        />

        <text
          x="100"
          y="1020"
          fontSize="25"
          fill={COLORS.muted}
        >
          NACA 2412
        </text>

        <text
          x="1820"
          y="1020"
          textAnchor="end"
          fontSize="25"
          fill={COLORS.muted}
        >
          {labels.footer}
        </text>
      </svg>
    </AbsoluteFill>
  );
};