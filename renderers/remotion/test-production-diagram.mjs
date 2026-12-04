
import path from "node:path";
import fs from "node:fs";
import { bundle } from "@remotion/bundler";
import {
  selectComposition,
  renderMedia
} from "@remotion/renderer";

import {
  validateProfessionalScene
} from "./src/professional/utils/validateScene.mjs";

const scene = {
  schemaVersion: "2.0",
  productionId: "video-900005",
  sceneId: "S001",
  language: "ar",
  title: "الدائرة الكهربائية",

  resolution: {
    width: 1280,
    height: 720,
    fps: 30
  },

  timing: {
    fps: 30,
    totalFrames: 300
  },

  background: {
    color: "#0B1424",
    grid: true,
    gradient: true
  },

  layers: [
    {
      id: "heading",
      type: "text",
      x: 80,
      y: 30,
      width: 1120,
      text: "الدَّائِرَةُ الْكَهْرَبَائِيَّةُ",
      fontSize: 48,
      color: "#F1F5F9",
      align: "center",
      direction: "rtl",
      startFrame: 0,
      durationInFrames: 300,
      fadeInFrames: 15,
      zIndex: 20
    },

    {
      id: "circuit",
      type: "diagram",
      x: 100,
      y: 130,
      width: 1080,
      height: 490,
      viewBoxWidth: 1000,
      viewBoxHeight: 500,
      startFrame: 0,
      durationInFrames: 300,
      opacity: 1,
      zIndex: 5,

      objects: [
        {
          id: "wire",
          type: "path",
          stroke: "#38BDF8",
          strokeWidth: 5,
          geometry: {
            d: "M150 210 V100 H350 L365 80 L385 120 L405 80 L425 120 L445 80 L465 120 L480 100 H850 V400 H150 V260"
          },
          keyframes: [
            { at: 0, draw: 0 },
            { at: 0.25, draw: 1 }
          ]
        },

        {
          id: "battery-positive",
          type: "line",
          stroke: "#FBBF24",
          strokeWidth: 7,
          geometry: {
            x1: 110,
            y1: 210,
            x2: 190,
            y2: 210
          },
          startRatio: 0.2
        },

        {
          id: "battery-negative",
          type: "line",
          stroke: "#FBBF24",
          strokeWidth: 7,
          geometry: {
            x1: 130,
            y1: 260,
            x2: 170,
            y2: 260
          },
          startRatio: 0.2
        },

        {
          id: "resistor-label",
          type: "text",
          fill: "#F1F5F9",
          geometry: {
            x: 415,
            y: 50,
            text: "الْمُقَاوَمَةُ",
            fontSize: 30,
            direction: "rtl"
          },
          startRatio: 0.25
        },

        {
          id: "voltage-label",
          type: "text",
          fill: "#FBBF24",
          geometry: {
            x: 85,
            y: 240,
            text: "V",
            fontSize: 34
          },
          startRatio: 0.25
        },

        ...Array.from({ length: 5 }, (_, i) => ({
          id: `current-${i}`,
          type: "circle",
          fill: "#4ADE80",
          stroke: "none",
          geometry: {
            cx: 150,
            cy: 100,
            r: 8
          },
          startRatio: 0.3 + i * 0.08,
          endRatio: 0.6 + i * 0.08,
          keyframes: [
            { at: 0, translateX: 0 },
            { at: 1, translateX: 190 }
          ]
        })),

        {
          id: "equation",
          type: "text",
          fill: "#F1F5F9",
          geometry: {
            x: 500,
            y: 320,
            text: "V = I × R",
            fontSize: 54,
            fontWeight: 700
          },
          startRatio: 0.4,
          keyframes: [
            { at: 0, opacity: 0, scale: 0.8 },
            { at: 0.15, opacity: 1, scale: 1 }
          ],
          pivotX: 500,
          pivotY: 320
        }
      ]
    },

    {
      id: "direction-diagram",
      type: "diagram",
      x: 500,
      y: 280,
      width: 350,
      height: 90,
      viewBoxWidth: 350,
      viewBoxHeight: 90,
      startFrame: 150,
      durationInFrames: 150,
      zIndex: 10,

      objects: [
        {
          id: "direction-arrow",
          type: "path",
          stroke: "#4ADE80",
          strokeWidth: 4,
          geometry: {
            d: "M20 25 H320 M300 10 L320 25 L300 40"
          },
          keyframes: [
            { at: 0, draw: 0 },
            { at: 0.3, draw: 1 }
          ]
        },
        {
          id: "direction-label",
          type: "text",
          fill: "#4ADE80",
          geometry: {
            x: 175,
            y: 70,
            text: "اتِّجَاهُ التَّيَّارِ",
            fontSize: 25,
            direction: "rtl"
          },
          startRatio: 0.3
        }
      ]
    },

    {
      id: "footer",
      type: "text",
      x: 100,
      y: 640,
      width: 1080,
      text: "قَانُونُ أُوم",
      fontSize: 30,
      color: "#94A3B8",
      align: "center",
      direction: "rtl",
      startFrame: 180,
      durationInFrames: 120,
      fadeInFrames: 15,
      zIndex: 20
    }
  ]
};

const validation = validateProfessionalScene(scene);

if (!validation.valid) {
  console.error(validation.errors);
  process.exit(1);
}

console.log("PRODUCTION VALIDATION PASSED");

const serveUrl = await bundle({
  entryPoint: path.resolve("src/index.jsx"),
  publicDir: path.resolve("public")
});

console.log("PRODUCTION BUNDLE CREATED");

const composition = await selectComposition({
  serveUrl,
  id: "ProfessionalScene",
  inputProps: scene,
  browserExecutable: "/usr/bin/chromium"
});

console.log("COMPOSITION SELECTED:", composition.id);

const output = "/output/production-diagram-test.mp4";

let lastProgress = -10;

await renderMedia({
  composition,
  serveUrl,
  inputProps: scene,
  codec: "h264",
  outputLocation: output,
  browserExecutable: "/usr/bin/chromium",
  concurrency: 2,
  pixelFormat: "yuv420p",
  colorSpace: "bt709",
  crf: 18,
  muted: true,
  timeoutInMilliseconds: 120000,

  onProgress: ({ progress }) => {
    const percentage = Math.floor(progress * 100);

    if (percentage >= lastProgress + 10) {
      console.log(`Rendering: ${percentage}%`);
      lastProgress = percentage;
    }
  }
});

console.log("RENDER COMPLETE");
console.log("OUTPUT:", output);
console.log("FILE SIZE:", fs.statSync(output).size);
