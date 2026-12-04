
import React from "react";

import {
  useCurrentFrame,
  interpolate,
  Easing
} from "remotion";

const DEFAULT_STATE = {
  translateX: 0,
  translateY: 0,
  rotation: 0,
  scale: 1,
  opacity: 1,
  draw: 1
};

const EASINGS = {
  linear: Easing.linear,
  easeIn: Easing.in(Easing.quad),
  easeOut: Easing.out(Easing.quad),
  easeInOut: Easing.inOut(Easing.quad)
};

function getAnimatedValue(
  keyframes,
  property,
  progress,
  fallback
) {
  const points = (keyframes ?? [])
    .filter(k => Number.isFinite(k[property]))
    .sort((a, b) => a.at - b.at);

  if (points.length === 0) {
    return fallback;
  }

  if (points.length === 1) {
    return points[0][property];
  }

  if (progress <= points[0].at) {
    return points[0][property];
  }

  const last = points[points.length - 1];

  if (progress >= last.at) {
    return last[property];
  }

  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];

    if (progress >= a.at && progress <= b.at) {
      return interpolate(
        progress,
        [a.at, b.at],
        [a[property], b[property]],
        {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing:
            EASINGS[b.easing] ?? Easing.linear
        }
      );
    }
  }

  return fallback;
}

function getObjectState(object, progress) {
  const state = {};

  for (const property of Object.keys(DEFAULT_STATE)) {
    state[property] = getAnimatedValue(
      object.keyframes,
      property,
      progress,
      DEFAULT_STATE[property]
    );
  }

  return state;
}

function renderPrimitive(object, state) {
  if (object.type !== "text" && state.draw <= 0) {
    return null;
  }

  const g = object.geometry ?? {};

  const common = {
    fill: object.fill ?? "none",
    stroke: object.stroke ?? "#38BDF8",
    strokeWidth: object.strokeWidth ?? 3,
    strokeLinecap: "round",
    strokeLinejoin: "round"
  };

  const drawing = state.draw < 1
    ? {
        pathLength: 1,
        strokeDasharray: "1 1",
        strokeDashoffset: 1 - state.draw,
        fill: "none"
      }
    : {};

  switch (object.type) {
    case "rect":
      return (
        <rect
          {...common}
          {...drawing}
          x={g.x}
          y={g.y}
          width={g.width}
          height={g.height}
          rx={g.rx ?? 0}
        />
      );

    case "circle":
      return (
        <circle
          {...common}
          {...drawing}
          cx={g.cx}
          cy={g.cy}
          r={g.r}
        />
      );

    case "ellipse":
      return (
        <ellipse
          {...common}
          {...drawing}
          cx={g.cx}
          cy={g.cy}
          rx={g.rx}
          ry={g.ry}
        />
      );

    case "line":
      return (
        <line
          {...common}
          {...drawing}
          x1={g.x1}
          y1={g.y1}
          x2={g.x2}
          y2={g.y2}
        />
      );

    case "polygon":
      return (
        <polygon
          {...common}
          {...drawing}
          points={g.points
            .map(p => p.join(","))
            .join(" ")}
        />
      );

    case "polyline":
      return (
        <polyline
          {...common}
          {...drawing}
          points={g.points
            .map(p => p.join(","))
            .join(" ")}
        />
      );

    case "path":
      return (
        <path
          {...common}
          {...drawing}
          d={g.d}
        />
      );

    case "text":
      return (
        <text
          x={g.x}
          y={g.y}
          fill={object.fill ?? "#F1F5F9"}
          fontSize={g.fontSize ?? 32}
          fontWeight={g.fontWeight ?? 500}
          textAnchor={g.textAnchor ?? "middle"}
          direction={g.direction ?? "ltr"}
          fontFamily="Noto Sans Arabic, Noto Sans, sans-serif"
        >
          {g.text}
        </text>
      );

    default:
      throw new Error(
        `Unsupported diagram primitive: ${object.type}`
      );
  }
}

function DiagramObject({ object, progress }) {
  const start = object.startRatio ?? 0;
  const end = object.endRatio ?? 1;

  if (
    end <= start ||
    progress < start ||
    progress > end
  ) {
    return null;
  }

  const localProgress = Math.max(
    0,
    Math.min(1, (progress - start) / (end - start))
  );

  const state = getObjectState(
    object,
    localProgress
  );

  const pivotX = object.pivotX ?? 0;
  const pivotY = object.pivotY ?? 0;

  const transform = [
    `translate(${state.translateX} ${state.translateY})`,
    `translate(${pivotX} ${pivotY})`,
    `rotate(${state.rotation})`,
    `scale(${state.scale})`,
    `translate(${-pivotX} ${-pivotY})`
  ].join(" ");

  return (
    <g
      transform={transform}
      opacity={
        (object.opacity ?? 1) * state.opacity
      }
    >
      {renderPrimitive(object, state)}
    </g>
  );
}

export function DiagramLayer({
  x = 0,
  y = 0,
  width,
  height,
  durationInFrames,
  fadeInFrames = 0,
  fadeOutFrames = 0,
  opacity = 1,
  zIndex = 1,
  viewBoxWidth = 1000,
  viewBoxHeight = 600,
  objects = []
}) {
  const frame = useCurrentFrame();

  const progress = Math.max(
    0,
    Math.min(
      1,
      frame / Math.max(1, durationInFrames - 1)
    )
  );

  const fadeIn = fadeInFrames > 0
    ? Math.min(1, frame / fadeInFrames)
    : 1;

  const fadeOut = fadeOutFrames > 0
    ? Math.max(
        0,
        Math.min(
          1,
          (durationInFrames - 1 - frame) /
            fadeOutFrames
        )
      )
    : 1;

  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        width,
        height,
        opacity: opacity * fadeIn * fadeOut,
        zIndex,
        overflow: "hidden"
      }}
    >
      <svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${viewBoxWidth} ${viewBoxHeight}`}
        preserveAspectRatio="xMidYMid meet"
      >
        {[...objects]
          .sort(
            (a, b) =>
              (a.zIndex ?? 0) - (b.zIndex ?? 0)
          )
          .map(object => (
            <DiagramObject
              key={object.id}
              object={object}
              progress={progress}
            />
          ))}
      </svg>
    </div>
  );
}

export default DiagramLayer;
