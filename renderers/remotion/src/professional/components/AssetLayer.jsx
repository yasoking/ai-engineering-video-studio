import { resolveMedia } from "../utils/resolveMedia";

import React from "react";

import {
  AbsoluteFill,
  OffthreadVideo,
  Img,
  Sequence,
  Freeze,
  Loop,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
};

const VideoContent = ({
  src,
  transparent,
  playbackRate,
  sourceStartFrame,
  playbackMode,
  sourceDurationSeconds,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const video = (
    <OffthreadVideo
      src={resolveMedia(src)}
      muted
      transparent={transparent}
      playbackRate={playbackRate}
      startFrom={sourceStartFrame}
      style={style}
    />
  );

  if (
    playbackMode === "normal" ||
    playbackMode === "stretch"
  ) {
    return video;
  }

  if (
    !Number.isFinite(sourceDurationSeconds) ||
    sourceDurationSeconds <= 0
  ) {
    throw new Error(
      "Advanced playback requires sourceDurationSeconds"
    );
  }

  const sourceFrames = Math.max(
    1,
    Math.floor(sourceDurationSeconds * fps + 0.000001)
  );

  if (playbackMode === "hold") {
    const lastFrame = sourceFrames - 1;

    if (frame >= sourceFrames) {
      return (
        <Freeze frame={lastFrame}>
          {video}
        </Freeze>
      );
    }

    return video;
  }

  if (playbackMode === "loop") {
    return (
      <Loop durationInFrames={sourceFrames} layout="none">
        {video}
      </Loop>
    );
  }

  throw new Error(
    `Unsupported playback mode: ${playbackMode}`
  );
};

const AssetContent = ({
  src,
  type,
  width,
  height,
  fit,
  opacity,
  fadeInFrames,
  fadeOutFrames,
  durationInFrames,
  playbackRate,
  playbackMode,
  sourceDurationSeconds,
  borderRadius,
  sourceStartFrame,
  transparent,
}) => {
  const frame = useCurrentFrame();

  const fadeIn = fadeInFrames > 0
    ? interpolate(
        frame,
        [0, fadeInFrames],
        [0, 1],
        clamp
      )
    : 1;

  const fadeOut = fadeOutFrames > 0
    ? interpolate(
        frame,
        [
          durationInFrames - fadeOutFrames,
          durationInFrames,
        ],
        [1, 0],
        clamp
      )
    : 1;

  const containerStyle = {
    width,
    height,
    opacity: opacity * fadeIn * fadeOut,
    borderRadius,
    overflow: "hidden",
    backgroundColor: "transparent",
  };

  const mediaStyle = {
    width: "100%",
    height: "100%",
    objectFit: fit,
    display: "block",
    backgroundColor: "transparent",
  };

  return (
    <div style={containerStyle}>
      {type === "image" ? (
        <Img
          src={resolveMedia(src)}
          style={mediaStyle}
        />
      ) : (
        <VideoContent
          src={src}
          transparent={transparent}
          playbackRate={playbackRate}
          sourceStartFrame={sourceStartFrame}
          playbackMode={playbackMode}
          sourceDurationSeconds={sourceDurationSeconds}
          style={mediaStyle}
        />
      )}
    </div>
  );
};

export const AssetLayer = ({
  src,
  type = "video",
  x = 0,
  y = 0,
  width = 1920,
  height = 1080,
  startFrame = 0,
  durationInFrames = 150,
  fadeInFrames = 0,
  fadeOutFrames = 0,
  opacity = 1,
  fit = "contain",
  playbackRate = 1,
  playbackMode = "normal",
  sourceDurationSeconds,
  sourceStartFrame = 0,
  borderRadius = 0,
  zIndex = 1,
  transparent = false,
}) => {
  if (!src) {
    throw new Error("AssetLayer requires src");
  }

  if (!["video", "image"].includes(type)) {
    throw new Error("Unsupported asset type");
  }

  if (
    !Number.isInteger(durationInFrames) ||
    durationInFrames < 1
  ) {
    throw new Error("Invalid asset duration");
  }

  return (
    <Sequence
      from={startFrame}
      durationInFrames={durationInFrames}
      layout="none"
    >
      <AbsoluteFill
        style={{
          left: x,
          top: y,
          width,
          height,
          overflow: "hidden",
          borderRadius,
          zIndex,
          backgroundColor: "transparent",
        }}
      >
        <AssetContent
          src={src}
          type={type}
          width={width}
          height={height}
          fit={fit}
          opacity={opacity}
          fadeInFrames={fadeInFrames}
          fadeOutFrames={fadeOutFrames}
          durationInFrames={durationInFrames}
          playbackRate={playbackRate}
          playbackMode={playbackMode}
          sourceDurationSeconds={sourceDurationSeconds}
          sourceStartFrame={sourceStartFrame}
          borderRadius={borderRadius}
          transparent={transparent}
        />
      </AbsoluteFill>
    </Sequence>
  );
};