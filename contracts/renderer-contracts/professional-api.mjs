
import path from "node:path";
import fs from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { performance } from "node:perf_hooks";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

import {
  selectComposition,
  renderMedia
} from "@remotion/renderer";

import {
  validateProfessionalScene
} from "./src/professional/utils/validateScene.mjs";

const execFileAsync = promisify(execFile);

const OUTPUT_ROOT = "/output";
const ASSET_ROOT = "/output/professional-assets";
const BROWSER_PATH = "/usr/bin/chromium";

class InputError extends Error {}

async function probeMedia(filePath) {
  const { stdout } = await execFileAsync(
    "ffprobe",
    [
      "-v", "error",
      "-show_streams",
      "-show_format",
      "-of", "json",
      filePath
    ],
    {
      timeout: 30000,
      maxBuffer: 4 * 1024 * 1024
    }
  );

  return JSON.parse(stdout);
}

function getDuration(metadata, stream) {
  const values = [
    stream?.duration,
    metadata.format?.duration
  ];

  for (const value of values) {
    const duration = Number(value);

    if (Number.isFinite(duration) && duration > 0) {
      return duration;
    }
  }

  throw new InputError("Unable to determine media duration");
}

async function resolveAsset(scene, src) {
  const prefix =
    `professional-assets/${scene.productionId}/${scene.sceneId}/`;

  if (
    typeof src !== "string" ||
    !src.startsWith(prefix)
  ) {
    throw new InputError(
      `Asset must belong to this production and scene: ${src}`
    );
  }

  const filename = src.slice(prefix.length);

  if (!/^[a-zA-Z0-9_-]+\.[a-zA-Z0-9]+$/.test(filename)) {
    throw new InputError(`Invalid asset filename: ${filename}`);
  }

  const expectedDirectory = path.join(
    ASSET_ROOT,
    scene.productionId,
    scene.sceneId
  );

  const filePath = path.join(
    expectedDirectory,
    filename
  );

  try {
    const realRoot = await fs.realpath(ASSET_ROOT);
    const realPath = await fs.realpath(filePath);

    const expectedPath = path.join(
      realRoot,
      scene.productionId,
      scene.sceneId,
      filename
    );

    if (realPath !== expectedPath) {
      throw new InputError("Unsafe asset path");
    }

    const stats = await fs.stat(realPath);

    if (!stats.isFile() || stats.size <= 0) {
      throw new InputError(`Empty or invalid asset: ${src}`);
    }

    return realPath;

  } catch (error) {
    if (error instanceof InputError) throw error;

    throw new InputError(`Asset unavailable: ${src}`);
  }
}
async function resolveNarration(scene, src) {
  const expectedSrc =
    `narration/${scene.productionId}/${scene.sceneId}.mp3`;

  if (src !== expectedSrc) {
    throw new InputError(
      "Narration must belong to the current production and scene"
    );
  }

  try {
    const realRoot = await fs.realpath(OUTPUT_ROOT);

    const expectedPath = path.join(
      realRoot,
      scene.productionId,
      "audio",
      `${scene.sceneId}.mp3`
    );

    const realPath = await fs.realpath(expectedPath);

    if (realPath !== expectedPath) {
      throw new InputError("Unsafe narration path");
    }

    const stats = await fs.stat(realPath);

    if (!stats.isFile() || stats.size <= 0) {
      throw new InputError("Narration is empty or invalid");
    }

    return realPath;

  } catch (error) {
    if (error instanceof InputError) {
      throw error;
    }

    throw new InputError(
      `Narration unavailable: ${src}`
    );
  }
}
async function validateAssets(scene) {
  const fps = scene.resolution.fps;
  const sceneDuration = scene.timing.totalFrames / fps;

  const cache = new Map();
  const verifiedAssets = [];

  async function inspect(src) {
    if (!cache.has(src)) {
      const filePath = src.startsWith("narration/")
  ? await resolveNarration(scene, src)
  : await resolveAsset(scene, src);

      try {
        const metadata = await probeMedia(filePath);
        cache.set(src, metadata);
      } catch {
        throw new InputError(`Unreadable media: ${src}`);
      }
    }

    return cache.get(src);
  }

  for (const layer of scene.layers) {
    if (!["video", "image"].includes(layer.type)) {
      continue;
    }

    const metadata = await inspect(layer.src);

    const videoStream = metadata.streams?.find(
      stream => stream.codec_type === "video"
    );

    if (!videoStream) {
      throw new InputError(
        `No visual stream: ${layer.src}`
      );
    }

    if (layer.type === "video") {
      const availableDuration = getDuration(
        metadata,
        videoStream
      );

const playbackRate = layer.playbackRate ?? 1;
const playbackMode = layer.playbackMode ?? "normal";

const sourceOffset =
  (layer.sourceStartFrame ?? 0) / fps;

const layerDuration =
  layer.durationInFrames / fps;

const declaredDuration =
  layer.sourceDurationSeconds;

const durationTolerance = 0.001;

if (declaredDuration !== undefined) {
  if (
    Math.abs(declaredDuration - availableDuration) >
    durationTolerance
  ) {
    throw new InputError(
      `Source duration mismatch: ${layer.src}. ` +
      `Declared ${declaredDuration.toFixed(3)}s, ` +
      `actual ${availableDuration.toFixed(3)}s`
    );
  }
}

if (sourceOffset >= availableDuration) {
  throw new InputError(
    `Source offset exceeds media duration: ${layer.src}`
  );
}

let requiredDuration;

switch (playbackMode) {
  case "normal":
    requiredDuration =
      sourceOffset + layerDuration * playbackRate;
    break;

  case "stretch":
    requiredDuration =
      layerDuration * playbackRate;
    break;

  case "hold":
  case "loop":
    requiredDuration = Math.min(
      layerDuration,
      availableDuration
    );
    break;

  default:
    throw new InputError(
      `Unsupported playback mode: ${playbackMode}`
    );
}

if (
  requiredDuration >
  availableDuration + durationTolerance
) {
  throw new InputError(
    `Asset too short: ${layer.src}. ` +
    `Required ${requiredDuration.toFixed(3)}s, ` +
    `available ${availableDuration.toFixed(3)}s`
  );
}

      if (layer.transparent === true) {
        const alphaMode = Object.entries(
          videoStream.tags ?? {}
        ).find(
          ([key]) => key.toLowerCase() === "alpha_mode"
        )?.[1];

        if (String(alphaMode) !== "1") {
          throw new InputError(
            `Missing alpha metadata: ${layer.src}`
          );
        }
      }

verifiedAssets.push({
  id: layer.id,
  src: layer.src,
  type: "video",
  durationSeconds: availableDuration,
  requiredSeconds: requiredDuration,
  layerDurationSeconds: layerDuration,
  playbackMode,
  playbackRate,
  transparent: layer.transparent ?? false,
  durationVerified: true
});

    } else {
      verifiedAssets.push({
        id: layer.id,
        src: layer.src,
        type: "image"
      });
    }
  }

  if (scene.audio?.src) {
    const metadata = await inspect(scene.audio.src);

    const audioStream = metadata.streams?.find(
      stream => stream.codec_type === "audio"
    );

    if (!audioStream) {
      throw new InputError("Narration has no audio stream");
    }

    const audioDuration = getDuration(
      metadata,
      audioStream
    );

    const audioStart =
      (scene.audio.startFrame ?? 0) / fps;

    if (audioStart + audioDuration > sceneDuration + 0.001) {
      throw new InputError(
        `Narration exceeds scene duration. ` +
        `Audio ends at ${(audioStart + audioDuration).toFixed(3)}s, ` +
        `scene ends at ${sceneDuration.toFixed(3)}s`
      );
    }

    verifiedAssets.push({
      src: scene.audio.src,
      type: "audio",
      durationSeconds: audioDuration
    });
  }

  return verifiedAssets;
}

function parseFrameRate(value) {
  const [numerator, denominator] =
    String(value).split("/").map(Number);

  return numerator / denominator;
}

async function verifyOutput(filePath, scene) {
  const metadata = await probeMedia(filePath);

  const video = metadata.streams?.find(
    stream => stream.codec_type === "video"
  );

  const audio = metadata.streams?.find(
    stream => stream.codec_type === "audio"
  );

  if (!video) {
    throw new Error("Rendered output has no video stream");
  }

  const expectedFrames = scene.timing.totalFrames;
  const expectedFps = scene.resolution.fps;

  const actualFrames = Number(video.nb_frames);
  const actualFps = parseFrameRate(video.r_frame_rate);

  const expectedDuration =
    expectedFrames / expectedFps;

  const actualDuration = getDuration(metadata, video);

  const errors = [];

  if (video.codec_name !== "h264") {
    errors.push("Incorrect video codec");
  }

  if (video.width !== scene.resolution.width) {
    errors.push("Incorrect video width");
  }

  if (video.height !== scene.resolution.height) {
    errors.push("Incorrect video height");
  }

  if (actualFps !== expectedFps) {
    errors.push("Incorrect frame rate");
  }

  if (actualFrames !== expectedFrames) {
    errors.push("Incorrect frame count");
  }

  if (
    Math.abs(actualDuration - expectedDuration) >
    1 / expectedFps
  ) {
    errors.push("Incorrect video duration");
  }

  if (scene.audio?.src && !audio) {
    errors.push("Missing narration stream");
  }

  if (errors.length) {
    throw new Error(errors.join("; "));
  }

  const stats = await fs.stat(filePath);

  if (stats.size <= 0) {
    throw new Error("Rendered output is empty");
  }

  return {
    width: video.width,
    height: video.height,
    fps: actualFps,
    totalFrames: actualFrames,
    videoDurationSeconds: actualDuration,
    videoSizeBytes: stats.size,
    videoCodec: video.codec_name,
    audioCodec: audio?.codec_name ?? null,
    hasAudio: Boolean(audio),
    ffprobeVerified: true
  };
}

export function registerProfessionalAPI(app, state) {
  app.post("/render-professional", async (req, res) => {
    const scene = req.body;

    const validation = validateProfessionalScene(scene);

    if (!validation.valid) {
      return res.status(400).json({
        success: false,
        errors: validation.errors
      });
    }

    const serveUrl = state.getBundle();

    if (!serveUrl) {
      return res.status(503).json({
        success: false,
        error: "Renderer is not ready"
      });
    }

    if (state.isRendering()) {
      return res.status(429).json({
        success: false,
        error: "Renderer is busy"
      });
    }

    state.setRendering(true);

    const startedAt = performance.now();
    let temporaryPath = null;

    try {
      const verifiedAssets = await validateAssets(scene);

      const outputDirectory = path.join(
        OUTPUT_ROOT,
        scene.productionId,
        "composed"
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

      const composition = await selectComposition({
        serveUrl,
        id: "ProfessionalScene",
        inputProps: scene,
        browserExecutable: BROWSER_PATH
      });

      let lastProgress = -10;

      await renderMedia({
        composition,
        serveUrl,
        inputProps: scene,
        codec: "h264",
        outputLocation: temporaryPath,
        browserExecutable: BROWSER_PATH,
        concurrency: 2,
        pixelFormat: "yuv420p",
colorSpace: "bt709",
imageFormat: "png",
        crf: 18,
        muted: !scene.audio?.src,
        timeoutInMilliseconds: 120000,

        onProgress: ({ progress }) => {
          const percent = Math.floor(progress * 100);

          if (percent >= lastProgress + 10) {
            lastProgress = percent;

            console.log(
              `Professional ${scene.sceneId}: ${percent}%`
            );
          }
        }
      });

      const outputMetadata = await verifyOutput(
        temporaryPath,
        scene
      );

      await fs.rename(temporaryPath, videoPath);
      temporaryPath = null;

      return res.json({
        success: true,
        schemaVersion: "2.0",
        productionId: scene.productionId,
        sceneId: scene.sceneId,
        renderer: "remotion-professional",
        compositionId: "ProfessionalScene",
        videoFile,
        videoPath,
        relativeVideoPath:
          `${scene.productionId}/composed/${videoFile}`,
        ...outputMetadata,
        verifiedAssets,
        layerCount: scene.layers.length,
        renderTimeSeconds: Number(
          ((performance.now() - startedAt) / 1000)
            .toFixed(3)
        ),
        renderStatus: "RENDERED",
        sceneStatus: "READY_FOR_ASSEMBLY"
      });

    } catch (error) {
      console.error("Professional rendering failed:", error);

      return res.status(
        error instanceof InputError ? 400 : 500
      ).json({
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

      state.setRendering(false);
    }
  });
}
