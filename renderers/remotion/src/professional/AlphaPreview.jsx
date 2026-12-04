
import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
} from "remotion";

import { AssetLayer } from "./components/AssetLayer";

export const AlphaPreview = () => {
  const frame = useCurrentFrame();

  const reveal = interpolate(
    frame,
    [12, 30],
    [0, 1],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  return (
    <AbsoluteFill
      style={{
        background:
          "radial-gradient(ellipse at 40% 40%, #19364D, #080D15 80%)",
        fontFamily: "Noto Sans, sans-serif",
        color: "#F1F5F9",
      }}
    >
      {/* Background engineering grid */}

      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(#ffffff09 1px, transparent 1px), linear-gradient(90deg, #ffffff09 1px, transparent 1px)",
          backgroundSize: "80px 80px",
        }}
      />

      {/* Transparent Blender animation */}

      <AssetLayer
        src="integration/wing_transparent.webm"
        type="video"
        transparent={true}
        x={100}
        y={130}
        width={1720}
        height={850}
        startFrame={0}
        durationInFrames={90}
        fadeInFrames={8}
        fadeOutFrames={0}
        zIndex={2}
      />

      {/* Professional header */}

      <div
        style={{
          position: "absolute",
          top: 55,
          left: 90,
          zIndex: 5,
          fontSize: 23,
          letterSpacing: 6,
          color: "#00D9FF",
        }}
      >
        AIRCRAFT STRUCTURES / 03
      </div>

      <div
        style={{
          position: "absolute",
          top: 100,
          left: 90,
          zIndex: 5,
          fontSize: 58,
          fontWeight: 700,
        }}
      >
        Inside an aircraft wing
      </div>

      {/* Animated technical information */}

      <div
        style={{
          position: "absolute",
          left: 90,
          bottom: 120,
          zIndex: 5,
          opacity: reveal,
          transform: `translateY(${(1 - reveal) * 25}px)`,
          borderLeft: "4px solid #00D9FF",
          paddingLeft: 25,
        }}
      >
        <div
          style={{
            color: "#00D9FF",
            fontSize: 30,
            fontWeight: 700,
          }}
        >
          INTERNAL STRUCTURE
        </div>

        <div
          style={{
            marginTop: 12,
            fontSize: 25,
            color: "#CBD5E1",
          }}
        >
          Wing skins, ribs and longitudinal spars
        </div>
      </div>

      {/* Technical footer */}

      <div
        style={{
          position: "absolute",
          bottom: 45,
          left: 90,
          right: 90,
          borderTop: "1px solid #ffffff25",
          paddingTop: 18,
          fontSize: 18,
          color: "#94A3B8",
          zIndex: 5,
        }}
      >
        EDUCATIONAL SCHEMATIC - NOT A STRUCTURAL SIMULATION
      </div>
    </AbsoluteFill>
  );
};
