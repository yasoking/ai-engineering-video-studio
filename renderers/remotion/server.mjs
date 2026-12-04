import express from "express";
import path from "node:path";
import fs from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { performance } from "node:perf_hooks";
import { registerProfessionalAPI } from "./professional-api.mjs";
import { bundle } from "@remotion/bundler";

import {
  selectComposition,
  renderMedia
} from "@remotion/renderer";

const app = express();

const PORT = 8001;
const OUTPUT_ROOT = "/output";
const BROWSER_PATH = "/usr/bin/chromium";

app.use(express.json({ limit: "2mb" }));
const PROFESSIONAL_ASSET_ROOT = path.join(
  OUTPUT_ROOT,
  "professional-assets"
);

app.use(
  "/professional-assets",
  express.static(PROFESSIONAL_ASSET_ROOT, {
    index: false,
    dotfiles: "deny",
    redirect: false,
    fallthrough: false,
    etag: true,
    maxAge: 0,
  })
);
app.get(
  "/narration/:productionId/:filename",
  async (req, res) => {
    const { productionId, filename } = req.params;

    if (
      !/^video-\d{1,20}$/.test(productionId) ||
      !/^S\d{3,12}\.mp3$/.test(filename)
    ) {
      return res.status(400).json({
        success: false,
        error: "Invalid narration identifier"
      });
    }

    try {
      const realRoot = await fs.realpath(OUTPUT_ROOT);

      const expectedPath = path.join(
        realRoot,
        productionId,
        "audio",
        filename
      );

      const realPath = await fs.realpath(expectedPath);

      if (realPath !== expectedPath) {
        return res.status(403).json({
          success: false,
          error: "Unsafe narration path"
        });
      }

      const stats = await fs.stat(realPath);

      if (!stats.isFile() || stats.size <= 0) {
        return res.status(404).json({
          success: false,
          error: "Narration unavailable"
        });
      }

      return res.sendFile(realPath, {
        dotfiles: "deny",
        acceptRanges: true,
        cacheControl: false,
        headers: {
          "Content-Type": "audio/mpeg",
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff"
        }
      });

    } catch (error) {
      return res.status(404).json({
        success: false,
        error: "Narration unavailable"
      });
    }
  }
);
let bundleLocation = null;
let rendering = false;

registerProfessionalAPI(app, {
  getBundle: () => bundleLocation,
  isRendering: () => rendering,
  setRendering: value => {
    rendering = value;
  }
});

function validateScene(scene) {
  const errors = [];

  if (!/^video-\d+$/.test(scene.productionId ?? "")) {
    errors.push("Invalid productionId");
  }

  if (!/^S\d{3,}$/.test(scene.sceneId ?? "")) {
    errors.push("Invalid sceneId");
  }

  if (scene.renderer !== "remotion") {
    errors.push("Invalid renderer");
  }

  if (!["ar", "en"].includes(scene.language)) {
    errors.push("Unsupported language");
  }

  if (
    typeof scene.title !== "string" ||
    !scene.title.trim()
  ) {
    errors.push("Missing scene title");
  }

  const resolution = scene.resolution ?? {};
  const timing = scene.timing ?? {};

  const supportedResolutions = [
    "1280x720",
    "1920x1080",
    "2560x1440",
    "3840x2160"
  ];

  const resolutionKey =
    `${resolution.width}x${resolution.height}`;

  if (!supportedResolutions.includes(resolutionKey)) {
    errors.push("Unsupported resolution");
  }

  if (![24, 25, 30, 60].includes(resolution.fps)) {
    errors.push("Unsupported frame rate");
  }

  if (
    !Number.isInteger(timing.totalFrames) ||
    timing.totalFrames <= 0 ||
    timing.totalFrames > 36000
  ) {
    errors.push("Invalid frame count");
  }

  if (timing.fps !== resolution.fps) {
    errors.push("Frame rate mismatch");
  }

  if (
    !Number.isFinite(scene.audioDurationSeconds) ||
    scene.audioDurationSeconds <= 0
  ) {
    errors.push("Invalid audio duration");
  }

  if (scene.audioStatus !== "GENERATED") {
    errors.push("Audio is not ready");
  }

  if (
    Number.isFinite(scene.audioDurationSeconds) &&
    timing.totalFrames / resolution.fps <
      scene.audioDurationSeconds
  ) {
    errors.push("Animation is shorter than narration");
  }

  return errors;
}

app.get("/health", (req, res) => {
  res.status(bundleLocation ? 200 : 503).json({
    status: bundleLocation ? "healthy" : "starting",
    service: "video-remotion-service",
    engine: "remotion",
    bundleReady: Boolean(bundleLocation),
    rendering,
    maxConcurrentRenders: 1
  });
});

app.post("/render", async (req, res) => {
  const scene = req.body ?? {};
  const errors = validateScene(scene);

  if (errors.length > 0) {
    return res.status(400).json({
      success: false,
      errors
    });
  }

  if (!bundleLocation) {
    return res.status(503).json({
      success: false,
      error: "Renderer is not ready"
    });
  }

  if (rendering) {
    return res.status(429).json({
      success: false,
      error: "Renderer is busy"
    });
  }

  rendering = true;

  const startTime = performance.now();

  let temporaryPath = null;

  try {
    const audioPath = path.join(
      OUTPUT_ROOT,
      scene.productionId,
      "audio",
      `${scene.sceneId}.mp3`
    );

    const audioStats = await fs.stat(audioPath);

    if (!audioStats.isFile() || audioStats.size <= 0) {
      throw new Error("Narration file is missing or empty");
    }

    const outputDirectory = path.join(
      OUTPUT_ROOT,
      scene.productionId,
      "video"
    );

    await fs.mkdir(outputDirectory, {
      recursive: true
    });

    const videoFile = `${scene.sceneId}.mp4`;

    const videoPath = path.join(
      outputDirectory,
      videoFile
    );

    temporaryPath = path.join(
      outputDirectory,
      `${scene.sceneId}-${randomUUID()}.tmp.mp4`
    );

    const inputProps = {
      title: scene.title,
      language: scene.language,
      visualConcept: scene.visualConcept ?? "",
      visualData: scene.visualData ?? {},
      equations: scene.equations ?? [],
      resolution: scene.resolution,
      timing: scene.timing
    };

    console.log(
      `Rendering ${scene.productionId}/${scene.sceneId}`
    );

    const composition = await selectComposition({
      serveUrl: bundleLocation,
      id: "EngineeringScene",
      inputProps,
      browserExecutable: BROWSER_PATH
    });

    let lastProgress = -10;

    await renderMedia({
      composition,
      serveUrl: bundleLocation,
      codec: "h264",
      outputLocation: temporaryPath,
      inputProps,
      browserExecutable: BROWSER_PATH,
      concurrency: 2,
      pixelFormat: "yuv420p",
      crf: 18,
      muted: true,
      timeoutInMilliseconds: 120000,

      onProgress: ({ progress }) => {
        const percent = Math.floor(progress * 100);

        if (percent >= lastProgress + 10) {
          lastProgress = percent;

          console.log(
            `${scene.sceneId}: ${percent}%`
          );
        }
      }
    });

    const stats = await fs.stat(temporaryPath);

    if (stats.size <= 0) {
      throw new Error("Rendered video is empty");
    }

    await fs.rename(temporaryPath, videoPath);

    temporaryPath = null;

    const renderTimeSeconds = Number(
      ((performance.now() - startTime) / 1000)
        .toFixed(3)
    );

    console.log(
      `Completed ${scene.sceneId} in ${renderTimeSeconds}s`
    );

    return res.json({
      success: true,
      productionId: scene.productionId,
      sceneId: scene.sceneId,
      renderer: "remotion",
      videoFile,
      videoPath,
      relativeVideoPath:
        `${scene.productionId}/video/${videoFile}`,
      videoSizeBytes: stats.size,
      videoDurationSeconds:
        composition.durationInFrames / composition.fps,
      totalFrames: composition.durationInFrames,
      fps: composition.fps,
      width: composition.width,
      height: composition.height,
      renderTimeSeconds,
      renderStatus: "RENDERED"
    });

  } catch (error) {
    console.error("Rendering failed:", error);

    return res.status(500).json({
      success: false,
      productionId: scene.productionId,
      sceneId: scene.sceneId,
      renderStatus: "FAILED",
      error: error.message
    });

  } finally {
    if (temporaryPath) {
      await fs.unlink(temporaryPath).catch(() => {});
    }

    rendering = false;
  }
});

async function start() {
  console.log("Bundling Remotion templates...");

  bundleLocation = await bundle({
    entryPoint: path.resolve("src/index.jsx"),
    publicDir: path.resolve("public")
  });

  console.log("Remotion bundle ready");

  app.listen(PORT, "0.0.0.0", () => {
    console.log(
      `Remotion rendering service listening on ${PORT}`
    );
  });
}

start().catch((error) => {
  console.error("Service startup failed:", error);
  process.exit(1);
});