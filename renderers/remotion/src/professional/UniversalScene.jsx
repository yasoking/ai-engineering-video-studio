import { resolveMedia } from "./utils/resolveMedia";
import { DiagramLayer } from "./components/DiagramLayer.jsx";
import React from "react";
import { AssetLayer } from "./components/AssetLayer";

import {
  AbsoluteFill,
  Audio,
  Sequence,

  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";


const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

const getOpacity = (frame, layer) => {
  const duration = layer.durationInFrames;
  const fadeIn = layer.fadeInFrames ?? 0;
  const fadeOut = layer.fadeOutFrames ?? 0;

  const enter = fadeIn > 0
    ? interpolate(frame, [0, fadeIn], [0, 1], clamp)
    : 1;

  const exit = fadeOut > 0
    ? interpolate(
        frame,
        [duration - fadeOut, duration],
        [1, 0],
        clamp
      )
    : 1;

  return enter * exit * (layer.opacity ?? 1);
};

const TextContent = ({ layer, language }) => {
  const frame = useCurrentFrame();

  const direction =
    layer.direction ?? (language === "ar" ? "rtl" : "ltr");

  return (
    <div
      dir={direction}
      style={{
        position: "absolute",
        left: layer.x ?? 0,
        top: layer.y ?? 0,
        width: layer.width ?? 1000,
        color: layer.color ?? "#F1F5F9", ...((layer.fontSize ?? 48) <= 36 && (layer.text ?? "").length <= 65 && (layer.width ?? 1000) <= 600 ? { backgroundColor: "rgba(15,30,46,0.92)", border: "1px solid rgba(125,211,252,0.30)", borderInlineStart: "4px solid #38BDF8", borderRadius: 10, padding: "10px 16px", boxShadow: "0 4px 16px rgba(0,0,0,0.25)" } : {}),
        fontSize: layer.fontSize ?? 48,
        fontWeight: layer.fontWeight ?? 600,
        fontFamily: language === "ar"
          ? '"Noto Sans Arabic", sans-serif'
          : '"Noto Sans", sans-serif',
        textAlign: layer.align ??
          (direction === "rtl" ? "right" : "left"),
        lineHeight: language === "ar" ? 1.5 : 1.28,
        whiteSpace: "pre-wrap", boxSizing: "border-box", textShadow: "0 2px 8px rgba(0,0,0,0.65)",
        overflowWrap: "break-word",
        opacity: getOpacity(frame, layer), transform: "translateY(" + (layer.fadeInFrames > 0 ? 12 * Math.pow(1 - interpolate(frame, [0, layer.fadeInFrames], [0, 1], clamp), 3) : 0) + "px)",
        zIndex: layer.zIndex ?? 10,
      }}
    >
      {layer.text}
    </div>
  );
};

const ArrowContent = ({ layer }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const x1 = layer.x1;
  const y1 = layer.y1;

  const growthLinear = interpolate(
    frame,
    [0, Math.max(1, layer.growthFrames ?? 15)],
    [0, 1],
    clamp
  );

  const growth = 1 - Math.pow(1 - growthLinear, 3); const x2 = x1 + (layer.x2 - x1) * growth;
  const y2 = y1 + (layer.y2 - y1) * growth;

  const angle = Math.atan2(y2 - y1, x2 - x1);
  const head = layer.headSize ?? 24;
  const color = layer.color ?? "#00D9FF";

  const points = [
    [x2, y2],
    [
      x2 - head * Math.cos(angle - Math.PI / 6),
      y2 - head * Math.sin(angle - Math.PI / 6),
    ],
    [
      x2 - head * Math.cos(angle + Math.PI / 6),
      y2 - head * Math.sin(angle + Math.PI / 6),
    ],
  ].map(p => p.join(",")).join(" ");

  return (
    <svg
      width={width}
      height={height}
      style={{
        position: "absolute",
        inset: 0,
        opacity: getOpacity(frame, layer),
        zIndex: layer.zIndex ?? 20,
        overflow: "visible",
        filter: layer.glow
          ? `drop-shadow(0 0 8px ${color})`
          : "none",
      }}
    >
      {growth > 0 && (
        <>
          <line
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke={color}
            strokeWidth={layer.strokeWidth ?? 6} strokeLinecap="round" strokeLinejoin="round"
          />
          <polygon points={points} fill={color} />
        </>
      )}
    </svg>
  );
};

const Background = ({ config = {} }) => {
  return (
    <AbsoluteFill
      style={{
        background: config.color ?? "#0B1424",
        backgroundImage: [
          config.grid
            ? "linear-gradient(rgba(148,190,220,0.045) 1px, transparent 1px)"
            : null,
          config.grid
            ? "linear-gradient(90deg, rgba(148,190,220,0.045) 1px, transparent 1px)"
            : null,
          config.gradient !== false
            ? "radial-gradient(ellipse at 45% 38%, #203B50 0%, #101D2D 55%, #080F1C 100%)"
            : null,
        ].filter(Boolean).join(",") || "none",
        backgroundSize: config.grid
          ? "80px 80px, 80px 80px, 100% 100%"
          : "100% 100%",
      }}
    />
  );
};

export const UniversalScene = ({
  language = "en",
  background = {},
  layers = [],
  audio = null,
}) => {
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <Background config={background} />


      {layers.map((layer) => {

        if (layer.type === "diagram") {
          return (
            <Sequence
              key={layer.id}
              from={layer.startFrame ?? 0}
              durationInFrames={layer.durationInFrames}
              layout="none"
            >
              <DiagramLayer {...layer} />
            </Sequence>
          );
        }

        if (layer.type === "video" ||
            layer.type === "image") {
          return (
            <AssetLayer
              key={layer.id}
              {...layer}
            />
          );
        }


        if (layer.type === "text" ||
            layer.type === "arrow") {
          return (
            <Sequence
              key={layer.id}
              from={layer.startFrame ?? 0}
              durationInFrames={layer.durationInFrames}
              layout="none"
            >
              {layer.type === "text" ? (
                <TextContent
                  layer={layer}
                  language={language}
                />
              ) : (
                <ArrowContent layer={layer} />
              )}
            </Sequence>
          );
        }

        throw new Error(
          `Unsupported layer type: ${layer.type}`
        );
      })}

      {audio?.src && (
        <Sequence
          from={audio.startFrame ?? 0}
          layout="none"
        >
          <Audio
            src={resolveMedia(audio.src)}
            volume={audio.volume ?? 1}
          />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};




