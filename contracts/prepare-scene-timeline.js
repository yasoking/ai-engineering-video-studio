// =====================================================
// PROFESSIONAL V2 - PREPARE SCENE TIMELINE
// =====================================================

const audioResults = $input.all();

const originalScenes =
  $("Split Scenes for Production").all();

// 1. Verify input completeness

if (originalScenes.length === 0) {
  throw new Error("No original scenes found.");
}

if (audioResults.length !== originalScenes.length) {
  throw new Error(
    "Narration result count does not match scene count."
  );
}

// 2. Timeline configuration

const END_PADDING_SECONDS = 0.5;

const sceneMap = new Map();
const processedScenes = new Set();

for (const item of originalScenes) {

  const scene = item.json;

  const key =
    `${scene.productionId}:${scene.sceneId}`;

  if (sceneMap.has(key)) {
    throw new Error(`Duplicate original scene: ${key}`);
  }

  sceneMap.set(key, scene);

}

// 3. Validate and merge narration results

const preparedScenes = audioResults.map((item, index) => {

  const audio = item.json;

  const key =
    `${audio.productionId}:${audio.sceneId}`;

  const scene = sceneMap.get(key);

  if (!scene) {
    throw new Error(`Unknown narration result: ${key}`);
  }

  if (processedScenes.has(key)) {
    throw new Error(`Duplicate narration result: ${key}`);
  }

  processedScenes.add(key);

  if (
    audio.success !== true ||
    audio.audioStatus !== "GENERATED"
  ) {
    throw new Error(
      `${key}: narration generation failed.`
    );
  }

  if (
    !Number.isFinite(audio.audioDurationSeconds) ||
    audio.audioDurationSeconds <= 0
  ) {
    throw new Error(
      `${key}: invalid audio duration.`
    );
  }

  if (
    !Number.isInteger(audio.audioSizeBytes) ||
    audio.audioSizeBytes <= 0
  ) {
    throw new Error(
      `${key}: invalid audio file size.`
    );
  }

  if (audio.audioPath !== scene.files.audio) {
    throw new Error(
      `${key}: unexpected audio output path.`
    );
  }

  // 4. Calculate frame-accurate scene duration

  const fps = scene.resolution.fps;

  if (![24, 25, 30, 60].includes(fps)) {
    throw new Error(`${key}: unsupported FPS.`);
  }

  const audioDuration =
    audio.audioDurationSeconds;

  const totalFrames = Math.ceil(
    (audioDuration + END_PADDING_SECONDS) * fps
  );

  if (totalFrames > 36000) {
    throw new Error(
      `${key}: exceeds compositor frame limit.`
    );
  }

  const durationSeconds =
    totalFrames / fps;

  const audioFrames =
    Math.ceil(audioDuration * fps);

  // 5. Convert relative layer timing into frames

  const timedLayers = scene.layers.map(layer => {

    const startFrame = Math.min(
      totalFrames - 1,
      Math.floor(layer.startRatio * totalFrames)
    );

    const endFrameExclusive = Math.min(
      totalFrames,
      Math.max(
        startFrame + 1,
        Math.ceil(layer.endRatio * totalFrames)
      )
    );

    const durationInFrames =
      endFrameExclusive - startFrame;

    const requestedFadeIn = Math.round(
      (layer.fadeInSeconds ?? 0.3) * fps
    );

    const requestedFadeOut = Math.round(
      (layer.fadeOutSeconds ?? 0.3) * fps
    );

    const maximumFade = Math.floor(
      durationInFrames / 2
    );

    const fadeInFrames = Math.min(
      requestedFadeIn,
      maximumFade
    );

    const fadeOutFrames = Math.min(
      requestedFadeOut,
      maximumFade
    );

    return {

      ...layer,

      startFrame,

      endFrameExclusive,

      durationInFrames,

      startSeconds:
        startFrame / fps,

      endSeconds:
        endFrameExclusive / fps,

      durationSeconds:
        durationInFrames / fps,

      fadeInFrames,

      fadeOutFrames

    };

  });

  // 6. Prepare asset usage information

  const assetUsage = scene.assets.map(asset => {

    const relatedLayers = timedLayers.filter(
      layer =>
        layer.type === "asset" &&
        layer.assetId === asset.assetId
    );

    if (relatedLayers.length === 0) {
      throw new Error(
        `${key}: unused asset ${asset.assetId}.`
      );
    }

    const longestLayerFrames = Math.max(
      ...relatedLayers.map(
        layer => layer.durationInFrames
      )
    );

    return {

      assetId: asset.assetId,

      engine: asset.engine,

      template: asset.template,

      requestedDurationSeconds:
        asset.animation.durationSeconds,

      longestLayerFrames,

      longestLayerSeconds:
        longestLayerFrames / fps,

      layerIds:
        relatedLayers.map(layer => layer.id),

      usageCount:
        relatedLayers.length

    };

  });

  // 7. Return complete scene package

  return {

    json: {

      ...scene,

      audioDurationSeconds:
        audioDuration,

      audioStatus: "GENERATED",

      audioMetadata: {

        voice: audio.voice,

        rate: audio.rate,

        pitch: audio.pitch,

        audioFile: audio.audioFile,

        audioPath: audio.audioPath,

        relativeAudioPath:
          audio.relativeAudioPath,

        audioSizeBytes:
          audio.audioSizeBytes

      },

      timing: {

        fps,

        audioFrames,

        totalFrames,

        durationSeconds,

        requestedEndPaddingSeconds:
          END_PADDING_SECONDS,

        actualEndPaddingSeconds:
          durationSeconds - audioDuration,

        globalStartFrame: null,

        globalEndFrameExclusive: null,

        globalStartSeconds: null,

        globalEndSeconds: null

      },

      layers: timedLayers,

      assetUsage,

      assetStatus:
        scene.requiresExternalAssets
          ? "PENDING"
          : "NOT_REQUIRED",

      renderStatus: "PENDING",

      sceneStatus:
        scene.requiresExternalAssets
          ? "READY_FOR_ASSET_GENERATION"
          : "READY_FOR_COMPOSITION",

      readyForAssetGeneration:
        scene.requiresExternalAssets,

      readyForComposition:
        !scene.requiresExternalAssets,

      readyForAssembly: false

    },

    pairedItem: {
      item: index
    }

  };

});

// 8. Sort scenes into production order

preparedScenes.sort(
  (a, b) =>
    a.json.sceneOrder - b.json.sceneOrder
);

// 9. Calculate continuous global timeline

let currentFrame = 0;

const productionFps =
  preparedScenes[0].json.resolution.fps;

const productionId =
  preparedScenes[0].json.productionId;

for (const item of preparedScenes) {

  const scene = item.json;
  const timing = scene.timing;

  if (
    scene.productionId !== productionId ||
    timing.fps !== productionFps
  ) {
    throw new Error(
      "Inconsistent production timeline."
    );
  }

  timing.globalStartFrame =
    currentFrame;

  timing.globalEndFrameExclusive =
    currentFrame + timing.totalFrames;

  timing.globalStartSeconds =
    timing.globalStartFrame / productionFps;

  timing.globalEndSeconds =
    timing.globalEndFrameExclusive / productionFps;

  currentFrame += timing.totalFrames;

}

// 10. Attach production timeline statistics

const totalProductionSeconds =
  currentFrame / productionFps;

for (const item of preparedScenes) {

  const targetSeconds =
    item.json.targetSeconds;

  item.json.productionTiming = {

    totalScenes:
      preparedScenes.length,

    fps:
      productionFps,

    totalFrames:
      currentFrame,

    durationSeconds:
      totalProductionSeconds,

    targetSeconds,

    durationDifferenceSeconds:
      totalProductionSeconds - targetSeconds,

    withinTargetTolerance:
      Math.abs(
        totalProductionSeconds - targetSeconds
      ) <= targetSeconds * 0.2

  };

}

return preparedScenes;
