
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

import { bundle } from "@remotion/bundler";

import {
  selectComposition,
  renderMedia
} from "@remotion/renderer";

import {
  validateProfessionalScene
} from "./src/professional/utils/validateScene.mjs";

const composition = JSON.parse(
  fs.readFileSync(
    "/tmp/n8n-diagram-composition.json",
    "utf8"
  )
);

const validation =
  validateProfessionalScene(composition);

assert.equal(
  validation.valid,
  true,
  JSON.stringify(validation.errors)
);

console.log("WORKFLOW COMPOSITION VALIDATION: PASS");

// Create isolated test media directory.

const publicDir = "/tmp/n8n-diagram-render-public";

const audioPath = path.join(
  publicDir,
  composition.audio.src
);

fs.mkdirSync(
  path.dirname(audioPath),
  { recursive: true }
);

// Generate temporary silent narration.

execFileSync("ffmpeg", [
  "-y",
  "-f", "lavfi",
  "-i", "anullsrc=r=44100:cl=mono",
  "-t", "10",
  "-c:a", "libmp3lame",
  audioPath
], {
  stdio: "ignore"
});

assert.ok(
  fs.statSync(audioPath).size > 0
);

console.log("TEMPORARY TEST AUDIO: READY");

// Bundle the real production renderer.

const serveUrl = await bundle({
  entryPoint: path.resolve("src/index.jsx"),
  publicDir
});

console.log("PRODUCTION BUNDLE: READY");

const selected = await selectComposition({
  serveUrl,
  id: "ProfessionalScene",
  inputProps: composition,
  browserExecutable: "/usr/bin/chromium"
});

assert.equal(
  selected.durationInFrames,
  315
);

assert.equal(selected.width, 1280);
assert.equal(selected.height, 720);
assert.equal(selected.fps, 30);

console.log("COMPOSITION METADATA: PASS");

const output =
  "/output/n8n-diagram-integration-test.mp4";

let lastProgress = -1;

await renderMedia({
  composition: selected,
  serveUrl,
  inputProps: composition,
  codec: "h264",
  outputLocation: output,
  browserExecutable: "/usr/bin/chromium",
  concurrency: 2,
  pixelFormat: "yuv420p",
  colorSpace: "bt709",
  crf: 18,
  muted: false,
  timeoutInMilliseconds: 120000,

  onProgress: ({ progress }) => {

    const percent =
      Math.floor(progress * 10) * 10;

    if (percent !== lastProgress) {

      lastProgress = percent;

      console.log(`RENDERING: ${percent}%`);
    }
  }
});

// Inspect the rendered video.

const probe = JSON.parse(
  execFileSync("ffprobe", [
    "-v", "error",
    "-show_streams",
    "-show_format",
    "-of", "json",
    output
  ], {
    encoding: "utf8"
  })
);

const video = probe.streams.find(
  stream => stream.codec_type === "video"
);

const audio = probe.streams.find(
  stream => stream.codec_type === "audio"
);

assert.ok(video);
assert.ok(audio);

assert.equal(video.codec_name, "h264");
assert.equal(video.width, 1280);
assert.equal(video.height, 720);
assert.equal(video.avg_frame_rate, "30/1");
assert.equal(Number(video.nb_frames), 315);

assert.ok(
  Math.abs(Number(video.duration) - 10.5)
    <= 1 / 30
);

console.log("VIDEO STREAM VALIDATION: PASS");
console.log("AUDIO STREAM VALIDATION: PASS");

console.log("========================================");
console.log("WORKFLOW-GENERATED RENDER: SUCCESS");
console.log("RESOLUTION: 1280x720");
console.log("FPS: 30");
console.log("TOTAL FRAMES: 315");
console.log("VIDEO DURATION: 10.5 seconds");
console.log("VIDEO CODEC: H264");
console.log("AUDIO CODEC:", audio.codec_name);
console.log("FILE SIZE:", fs.statSync(output).size);
console.log("OUTPUT:", output);
console.log("ALL RENDER INTEGRATION TESTS PASSED");
console.log("========================================");
