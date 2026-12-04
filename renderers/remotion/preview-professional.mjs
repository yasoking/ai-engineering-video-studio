
import { bundle } from "@remotion/bundler";
import {
  selectComposition,
  renderStill,
  renderMedia
} from "@remotion/renderer";

import fs from "node:fs/promises";
import path from "node:path";
import { performance } from "node:perf_hooks";

const OUTPUT = "/output/remotion-professional";
const BROWSER = "/usr/bin/chromium";

await fs.mkdir(OUTPUT, { recursive: true });

console.log("BUNDLING_PROFESSIONAL_COMPOSITION");

const serveUrl = await bundle({
  entryPoint: "/app/src/professional/preview-entry.jsx"
});

console.log("BUNDLE_READY");

for (const language of ["en", "ar"]) {

  const inputProps = { language };

  const composition = await selectComposition({
    serveUrl,
    id: "ProfessionalPreview",
    inputProps,
    browserExecutable: BROWSER
  });

  console.log("COMPOSITION:", {
    language,
    width: composition.width,
    height: composition.height,
    fps: composition.fps,
    frames: composition.durationInFrames
  });

  const output = path.join(
    OUTPUT,
    `professional_${language}.png`
  );

  const start = performance.now();

  await renderStill({
    composition,
    serveUrl,
    inputProps,
    output,
    frame: 120,
    imageFormat: "png",
    browserExecutable: BROWSER
  });

  const stat = await fs.stat(output);

  console.log("PREVIEW_GENERATED:", {
    language,
    output,
    sizeBytes: stat.size,
    renderSeconds: Number(
      ((performance.now() - start) / 1000).toFixed(2)
    )
  });
}

console.log("RENDERING_ENGLISH_ANIMATION");

const inputProps = { language: "en" };

const composition = await selectComposition({
  serveUrl,
  id: "ProfessionalPreview",
  inputProps,
  browserExecutable: BROWSER
});

const start = performance.now();

const videoPath = path.join(
  OUTPUT,
  "professional_en.mp4"
);

await renderMedia({
  composition,
  serveUrl,
  inputProps,
  codec: "h264",
  outputLocation: videoPath,
  browserExecutable: BROWSER,
  concurrency: 2,
  pixelFormat: "yuv420p",
  crf: 18,
  muted: true,

  onProgress: ({ progress }) => {
    console.log(
      "RENDER_PROGRESS:",
      Math.round(progress * 100) + "%"
    );
  }
});

const stat = await fs.stat(videoPath);

console.log("VIDEO_GENERATED:", {
  output: videoPath,
  sizeBytes: stat.size,
  renderSeconds: Number(
    ((performance.now() - start) / 1000).toFixed(2)
  )
});

console.log("PROFESSIONAL_PREVIEW_OK");
