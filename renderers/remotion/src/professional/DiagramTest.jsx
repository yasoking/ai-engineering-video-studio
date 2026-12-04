
import React from "react";

import {
  AbsoluteFill,
  Composition,
  registerRoot
} from "remotion";

import DiagramLayer from "./components/DiagramLayer";

const objects = [
  {
    id: "title",
    type: "text",
    fill: "#F1F5F9",
    geometry: {
      x: 500,
      y: 55,
      text: "UNIVERSAL ENGINEERING ANIMATION",
      fontSize: 30
    }
  },
  {
    id: "rotor",
    type: "circle",
    fill: "#164E63",
    stroke: "#38BDF8",
    strokeWidth: 4,
    geometry: {
      cx: 260,
      cy: 300,
      r: 120
    }
  },
  ...Array.from({ length: 6 }, (_, i) => {
    const angle = i * Math.PI / 3;

    return {
      id: `spoke-${i}`,
      type: "line",
      stroke: "#38BDF8",
      strokeWidth: 12,
      pivotX: 260,
      pivotY: 300,
      geometry: {
        x1: 260,
        y1: 300,
        x2: 260 + 100 * Math.cos(angle),
        y2: 300 + 100 * Math.sin(angle)
      },
      keyframes: [
        { at: 0, rotation: 0 },
        { at: 1, rotation: 1080 }
      ]
    };
  }),
  {
    id: "shaft",
    type: "circle",
    fill: "#FBBF24",
    stroke: "#F1F5F9",
    geometry: {
      cx: 260,
      cy: 300,
      r: 18
    }
  },
  {
    id: "axis-x",
    type: "line",
    stroke: "#94A3B8",
    geometry: {
      x1: 500,
      y1: 430,
      x2: 950,
      y2: 430
    }
  },
  {
    id: "axis-y",
    type: "line",
    stroke: "#94A3B8",
    geometry: {
      x1: 500,
      y1: 160,
      x2: 500,
      y2: 430
    }
  },
  {
    id: "response-curve",
    type: "path",
    stroke: "#4ADE80",
    strokeWidth: 5,
    geometry: {
      d: "M500 430 C540 430 555 150 620 220 S710 300 750 255 S850 265 950 260"
    },
    keyframes: [
      { at: 0, draw: 0 },
      { at: 0.85, draw: 1 }
    ]
  },
  {
    id: "particle-track",
    type: "line",
    stroke: "#475569",
    geometry: {
      x1: 500,
      y1: 490,
      x2: 950,
      y2: 490
    }
  },
  {
    id: "moving-particle",
    type: "circle",
    fill: "#FBBF24",
    stroke: "#FBBF24",
    geometry: {
      cx: 500,
      cy: 490,
      r: 10
    },
    keyframes: [
      { at: 0, translateX: 0 },
      { at: 1, translateX: 450 }
    ]
  },
  {
    id: "rotor-label",
    type: "text",
    fill: "#38BDF8",
    geometry: {
      x: 260,
      y: 470,
      text: "Rotational motion",
      fontSize: 25
    }
  },
  {
    id: "graph-label",
    type: "text",
    fill: "#4ADE80",
    geometry: {
      x: 725,
      y: 130,
      text: "Progressive curve drawing",
      fontSize: 24
    }
  },
  {
    id: "footer",
    type: "text",
    fill: "#94A3B8",
    geometry: {
      x: 500,
      y: 570,
      text: "Frame-based SVG rendering test",
      fontSize: 22
    }
  }
];

function DiagramTest() {
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0B1424"
      }}
    >
      <DiagramLayer
        x={0}
        y={0}
        width={1280}
        height={720}
        durationInFrames={240}
        viewBoxWidth={1000}
        viewBoxHeight={600}
        objects={objects}
      />
    </AbsoluteFill>
  );
}

function Root() {
  return (
    <Composition
      id="DiagramTest"
      component={DiagramTest}
      durationInFrames={240}
      fps={30}
      width={1280}
      height={720}
    />
  );
}

registerRoot(Root);
