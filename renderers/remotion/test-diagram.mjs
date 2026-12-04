
import path from "node:path";
import fs from "node:fs/promises";
import { bundle } from "@remotion/bundler";

import {
  selectComposition,
  renderMedia
} from "@remotion/renderer";

const output =
  "/output/diagram-engine-test.mp4";

console.log("Bundling isolated diagram test...");

const serveUrl = await bundle({
  entryPoint: path.resolve(
    "src/professional/DiagramTest.jsx"
  )
});

console.log("Selecting composition...");

const composition = await selectComposition({
  serveUrl,
  id: "DiagramTest",
  browserExecutable: "/usr/bin/chromium"
});

console.log("Composition:", {
  width: composition.width,
  height: composition.height,
  fps: composition.fps,
  frames: composition.durationInFrames
});

let lastProgress = -10;

await renderMedia({
  composition,
  serveUrl,
  codec: "h264",
  outputLocation: output,
  browserExecutable: "/usr/bin/chromium",
  concurrency: 2,
  pixelFormat: "yuv420p",
  crf: 18,
  muted: true,
  timeoutInMilliseconds: 120000,

  onProgress: ({ progress }) => {
    const percent = Math.floor(progress * 100);

    if (percent >= lastProgress + 10) {
      lastProgress = percent;
      console.log(`Rendering: ${percent}%`);
    }
  }
});

const stats = await fs.stat(output);

console.log(JSON.stringify({
  success: stats.size > 0,
  output,
  sizeBytes: stats.size,
  durationSeconds:
    composition.durationInFrames / composition.fps
}, null, 2));
