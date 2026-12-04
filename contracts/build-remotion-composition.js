// =====================================================
// PROFESSIONAL V2 - BUILD REMOTION COMPOSITION
// =====================================================

const items = $input.all();

if (items.length === 0) {
  throw new Error("No scenes received.");
}

const seenScenes = new Set();

const finite = value =>
  typeof value === "number" && Number.isFinite(value);

const integer = value =>
  Number.isInteger(value);

function requireCheck(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

// =====================================================
// BUILD EACH SCENE
// =====================================================

const results = items.map((item, index) => {

  const scene = item.json;

  const productionId = scene.productionId;
  const sceneId = scene.sceneId;
  const sceneKey = `${productionId}:${sceneId}`;

  const warnings = [];

  const check = (condition, message) =>
    requireCheck(condition, `${sceneKey}: ${message}`);

  // ---------------------------------------------------
  // 1. Validate scene identity and readiness
  // ---------------------------------------------------

  check(
    scene.schemaVersion === "2.0",
    "Unsupported schema version."
  );

  check(
    /^video-\d{1,20}$/.test(productionId),
    "Invalid production ID."
  );

  check(
    /^S\d{3,12}$/.test(sceneId),
    "Invalid scene ID."
  );

  check(
    !seenScenes.has(sceneKey),
    "Duplicate scene."
  );

  seenScenes.add(sceneKey);

  check(
    scene.readyForComposition === true,
    "Scene is not ready for composition."
  );

  check(
    scene.audioStatus === "GENERATED",
    "Narration has not been generated."
  );

  check(
    scene.assetCollection?.allAssetsValidated === true,
    "External assets have not been validated."
  );

  check(
    ["ar", "en"].includes(scene.language),
    "Unsupported language."
  );

  check(
    typeof scene.title === "string" &&
    scene.title.trim().length > 0,
    "Missing scene title."
  );

  // ---------------------------------------------------
  // 2. Validate resolution and timing
  // ---------------------------------------------------

  const resolution = scene.resolution;
  const timing = scene.timing;

  check(
    resolution && timing,
    "Missing resolution or timing."
  );

  const { width, height, fps } = resolution;
  const totalFrames = timing.totalFrames;

  const supportedResolution =
    (width === 1920 && height === 1080) ||
    (width === 1280 && height === 720);

  check(
    supportedResolution,
    "Unsupported composition resolution."
  );

  check(
    [24, 25, 30, 60].includes(fps),
    "Unsupported frame rate."
  );

  check(
    timing.fps === fps,
    "Timeline FPS mismatch."
  );

  check(
    integer(totalFrames) &&
    totalFrames > 0 &&
    totalFrames <= 36000,
    "Invalid scene frame count."
  );

  const durationSeconds = totalFrames / fps;

  check(
    finite(scene.audioDurationSeconds) &&
    scene.audioDurationSeconds > 0 &&
    scene.audioDurationSeconds <= durationSeconds,
    "Narration does not fit the scene."
  );

  // ---------------------------------------------------
  // 3. Validate original narration
  // ---------------------------------------------------

  const expectedAudioPath =
    `/output/${productionId}/audio/${sceneId}.mp3`;

  check(
    scene.audioMetadata?.audioPath === expectedAudioPath,
    "Unexpected narration file path."
  );

  check(
    scene.audioMetadata?.audioSizeBytes > 0,
    "Narration file is empty."
  );

  const audio = {
    src: `narration/${productionId}/${sceneId}.mp3`,
    startFrame: 0,
    volume: 1
  };

  // ---------------------------------------------------
  // 4. Build generated asset registry
  // ---------------------------------------------------

  check(
    Array.isArray(scene.generatedAssets),
    "Missing generated assets array."
  );

  check(
    Array.isArray(scene.assets),
    "Missing original asset definitions."
  );

  const assetMap = new Map();

  for (const asset of scene.generatedAssets) {

    check(
      /^[A-Za-z0-9_-]{1,64}$/.test(asset.assetId),
      "Invalid generated asset ID."
    );

    check(
      !assetMap.has(asset.assetId),
      `Duplicate asset: ${asset.assetId}`
    );

    check(
      asset.validationPassed === true,
      `Asset validation failed: ${asset.assetId}`
    );

    check(
      ["blender", "manim"].includes(asset.engine),
      `Unsupported engine: ${asset.engine}`
    );

    check(
      asset.type === "video" &&
      asset.codec === "vp9" &&
      asset.transparent === true,
      `Unexpected asset format: ${asset.assetId}`
    );

    const expectedSrc =
      `professional-assets/${productionId}/${sceneId}/${asset.assetId}.webm`;

    check(
      asset.src === expectedSrc,
      `Asset path mismatch: ${asset.assetId}`
    );

    check(
      asset.absolutePath === `/output/${expectedSrc}`,
      `Absolute asset path mismatch: ${asset.assetId}`
    );

    check(
      finite(asset.durationSeconds) &&
      asset.durationSeconds > 0 &&
      asset.durationSeconds <= 3600,
      `Invalid asset duration: ${asset.assetId}`
    );

    check(
      integer(asset.totalFrames) &&
      asset.totalFrames > 0 &&
      finite(asset.fps) &&
      asset.fps > 0,
      `Invalid asset timing: ${asset.assetId}`
    );

    check(
      Math.abs(
        asset.totalFrames / asset.fps -
        asset.durationSeconds
      ) <= 0.001,
      `Asset frame duration mismatch: ${asset.assetId}`
    );

    check(
      asset.sizeBytes > 0,
      `Empty asset: ${asset.assetId}`
    );

    assetMap.set(asset.assetId, asset);
  }

  check(
    assetMap.size === scene.assets.length,
    "Generated asset count mismatch."
  );

  for (const original of scene.assets) {

    const generated = assetMap.get(original.assetId);

    check(
      generated &&
      generated.engine === original.engine &&
      generated.template === original.template,
      `Missing or mismatched asset: ${original.assetId}`
    );
  }

  // ---------------------------------------------------
  // 5. Validate and convert composition layers
  // ---------------------------------------------------

  check(
    Array.isArray(scene.layers) &&
    scene.layers.length > 0 &&
    scene.layers.length <= 100,
    "Invalid composition layer count."
  );

  const layerIds = new Set();
  const playbackReport = [];

  const layers = scene.layers.map((layer, layerIndex) => {

    const label = layer.id || `Layer ${layerIndex + 1}`;

    check(
      /^[A-Za-z0-9_-]{1,64}$/.test(layer.id),
      `Invalid layer ID: ${label}`
    );

    check(
      !layerIds.has(layer.id),
      `Duplicate layer: ${label}`
    );

    layerIds.add(layer.id);

    const startFrame = layer.startFrame ?? 0;
    const durationInFrames = layer.durationInFrames;

    check(
      integer(startFrame) &&
      startFrame >= 0 &&
      integer(durationInFrames) &&
      durationInFrames > 0 &&
      startFrame + durationInFrames <= totalFrames,
      `Invalid layer timing: ${label}`
    );

    const fadeInFrames = layer.fadeInFrames ?? 0;
    const fadeOutFrames = layer.fadeOutFrames ?? 0;

    check(
      integer(fadeInFrames) &&
      integer(fadeOutFrames) &&
      fadeInFrames >= 0 &&
      fadeOutFrames >= 0 &&
      fadeInFrames + fadeOutFrames <= durationInFrames,
      `Invalid fade timing: ${label}`
    );

    const opacity = layer.opacity ?? 1;
    const zIndex = layer.zIndex ?? 0;

    check(
      finite(opacity) &&
      opacity >= 0 &&
      opacity <= 1,
      `Invalid opacity: ${label}`
    );

    check(
      integer(zIndex) &&
      zIndex >= 0 &&
      zIndex <= 1000,
      `Invalid zIndex: ${label}`
    );

    const base = {
      id: layer.id,
      startFrame,
      durationInFrames,
      fadeInFrames,
      fadeOutFrames,
      opacity,
      zIndex
    };

    // -------------------------------------------------
    // 5A. Asset layer: Blender or Manim
    // -------------------------------------------------

    if (layer.type === "asset") {

      const asset = assetMap.get(layer.assetId);

      check(
        !!asset,
        `Missing generated asset: ${layer.assetId}`
      );

      const x = layer.x ?? 0;
      const y = layer.y ?? 0;

      check(
        finite(x) &&
        finite(y) &&
        finite(layer.width) &&
        finite(layer.height) &&
        x >= 0 &&
        y >= 0 &&
        layer.width > 0 &&
        layer.height > 0 &&
        x + layer.width <= width &&
        y + layer.height <= height,
        `Asset exceeds composition bounds: ${label}`
      );

      const sourceDuration = asset.durationSeconds;
      const layerDuration = durationInFrames / fps;

      const explicitMode =
        layer.playbackMode !== undefined;

      let playbackMode = layer.playbackMode;

      const sourceStartFrame =
        layer.sourceStartFrame ?? 0;

      check(
        integer(sourceStartFrame) &&
        sourceStartFrame >= 0 &&
        sourceStartFrame / fps < sourceDuration,
        `Invalid source offset: ${label}`
      );

      // Default playback selection

      if (!explicitMode) {

        if (
          sourceStartFrame !== 0 ||
          layer.playbackRate !== undefined
        ) {

          playbackMode = "normal";

        } else if (asset.engine === "blender") {

          playbackMode = "hold";

        } else {

          playbackMode =
            layerDuration <= sourceDuration
              ? "normal"
              : "hold";
        }
      }

      check(
        ["normal", "stretch", "hold", "loop"]
          .includes(playbackMode),
        `Unsupported playback mode: ${label}`
      );

      let playbackRate = 1;

      // STRETCH: fit the full asset into the layer

      if (playbackMode === "stretch") {

        playbackRate =
          sourceDuration / layerDuration;

        if (
          playbackRate < 0.25 ||
          playbackRate > 4
        ) {

          check(
            !explicitMode,
            `Explicit stretch rate is outside 0.25x-4x: ${label}`
          );

          playbackMode = "hold";
          playbackRate = 1;

          warnings.push(
            `${label}: Stretch rate outside supported range; using HOLD.`
          );
        }
      }

      // NORMAL: preserve the original playback speed

      if (playbackMode === "normal") {

        playbackRate = layer.playbackRate ?? 1;

        check(
          finite(playbackRate) &&
          playbackRate >= 0.25 &&
          playbackRate <= 4,
          `Invalid playback rate: ${label}`
        );

        const requiredDuration =
          sourceStartFrame / fps +
          layerDuration * playbackRate;

        check(
          requiredDuration <= sourceDuration + 0.001,
          `Source asset is too short for NORMAL playback: ${label}`
        );
      }

      // HOLD and LOOP use original speed

      if (
        playbackMode === "hold" ||
        playbackMode === "loop"
      ) {
        playbackRate = 1;

        check(
          sourceDuration * fps >= 1,
          `Asset is shorter than one composition frame: ${label}`
        );
      }

      check(
        playbackMode === "normal" ||
        sourceStartFrame === 0,
        `Advanced playback requires zero source offset: ${label}`
      );

      if (layer.playbackRate !== undefined) {

        check(
          finite(layer.playbackRate) &&
          Math.abs(
            layer.playbackRate - playbackRate
          ) <= 0.000001,
          `Explicit playback rate conflicts with mode: ${label}`
        );
      }

      const fit = layer.fit ?? "contain";

      check(
        ["contain", "cover", "fill"].includes(fit),
        `Invalid asset fit: ${label}`
      );

      playbackReport.push({
        layerId: layer.id,
        assetId: asset.assetId,
        engine: asset.engine,
        sourceDurationSeconds: sourceDuration,
        layerDurationSeconds: layerDuration,
        playbackMode,
        playbackRate,
        heldSeconds:
          playbackMode === "hold"
            ? Math.max(0, layerDuration - sourceDuration)
            : 0,
        loopCycles:
          playbackMode === "loop"
            ? layerDuration / sourceDuration
            : null
      });

      return {
        ...base,
        type: "video",
        src: asset.src,
        x,
        y,
        width: layer.width,
        height: layer.height,
        fit,
        transparent: true,
        borderRadius: layer.borderRadius ?? 0,
        playbackMode,
        playbackRate,
        sourceDurationSeconds: sourceDuration,
        sourceStartFrame
      };
    }

    // -------------------------------------------------
    // 5B. Text layer
    // -------------------------------------------------

    if (layer.type === "text") {

      const x = layer.x ?? 0;
      const y = layer.y ?? 0;
      const fontSize = layer.fontSize ?? 48;

      check(
        typeof layer.text === "string" &&
        layer.text.trim().length > 0 &&
        layer.text.length <= 2000,
        `Invalid text content: ${label}`
      );

      check(
        finite(x) &&
        finite(y) &&
        finite(layer.width) &&
        x >= 0 &&
        y >= 0 &&
        y < height &&
        layer.width > 0 &&
        x + layer.width <= width,
        `Invalid text bounds: ${label}`
      );

      check(
        finite(fontSize) &&
        fontSize >= 12 &&
        fontSize <= 200,
        `Invalid font size: ${label}`
      );

      const direction =
        layer.direction ??
        (scene.language === "ar" ? "rtl" : "ltr");

      const align =
        layer.align ??
        (direction === "rtl" ? "right" : "left");

      check(
        ["rtl", "ltr"].includes(direction),
        `Invalid text direction: ${label}`
      );

      check(
        ["left", "center", "right"].includes(align),
        `Invalid text alignment: ${label}`
      );

      return {
        ...base,
        type: "text",
        text: layer.text,
        x,
        y,
        width: layer.width,
        fontSize,
        fontWeight: layer.fontWeight ?? 600,
        color: layer.color ?? "#F8FAFC",
        direction,
        align,
        lineHeight: layer.lineHeight ?? 1.45
      };
    }

    // -------------------------------------------------
    // 5C. Arrow layer
    // -------------------------------------------------

    if (layer.type === "arrow") {

      const { x1, y1, x2, y2 } = layer;

      check(
        [x1, y1, x2, y2].every(finite),
        `Invalid arrow coordinates: ${label}`
      );

      check(
        x1 >= 0 && x1 <= width &&
        x2 >= 0 && x2 <= width &&
        y1 >= 0 && y1 <= height &&
        y2 >= 0 && y2 <= height,
        `Arrow exceeds composition bounds: ${label}`
      );

      check(
        x1 !== x2 || y1 !== y2,
        `Arrow has zero length: ${label}`
      );

      const growthFrames =
        layer.growthFrames ??
        Math.min(15, durationInFrames);

      check(
        integer(growthFrames) &&
        growthFrames >= 0 &&
        growthFrames <= durationInFrames,
        `Invalid arrow animation timing: ${label}`
      );

      return {
        ...base,
        type: "arrow",
        x1,
        y1,
        x2,
        y2,
        color: layer.color ?? "#38BDF8",
        strokeWidth: layer.strokeWidth ?? 6,
        headSize: layer.headSize ?? 24,
        glow: layer.glow ?? false,
        growthFrames
      };
    }

    throw new Error(
      `${sceneKey}: Unsupported layer type: ${layer.type}`
    );
  });

  // ---------------------------------------------------
  // 6. Construct final Remotion request
  // ---------------------------------------------------

  const composition = {
    schemaVersion: "2.0",
    productionId,
    sceneId,
    language: scene.language,
    title: scene.title,

    resolution: {
      width,
      height,
      fps
    },

    timing: {
      fps,
      totalFrames
    },

    background: {
      color: "#0B1424",
      grid: true,
      gradient: true,
      ...(scene.background ?? {})
    },

    layers,
    audio
  };

  // ---------------------------------------------------
  // 7. Return complete scene and composition
  // ---------------------------------------------------

  return {
    json: {
      ...scene,

      composition,

      compositionMetadata: {
        compositionId: "ProfessionalScene",
        renderer: "remotion-professional",
        width,
        height,
        fps,
        totalFrames,
        durationSeconds,
        audioDurationSeconds:
          scene.audioDurationSeconds,
        layerCount: layers.length,
        generatedAssetCount: assetMap.size,
        playbackReport,
        warnings,
        builderValidationPassed: true
      },

      compositionStatus: "BUILT",
      renderStatus: "PENDING",
      sceneStatus: "READY_FOR_RENDERING",
      readyForComposition: true,
      readyForRendering: true,
      readyForAssembly: false
    },

    pairedItem: {
      item: index
    }
  };
});

// =====================================================
// 8. Verify production consistency and scene order
// =====================================================

const productionId = results[0].json.productionId;
const totalScenes = results[0].json.totalScenes;
const resolution = results[0].json.resolution;

requireCheck(
  results.length === totalScenes,
  "Production scene count mismatch."
);

for (const item of results) {

  const scene = item.json;

  requireCheck(
    scene.productionId === productionId,
    "Multiple productions received in one execution."
  );

  requireCheck(
    scene.totalScenes === totalScenes &&
    scene.resolution.width === resolution.width &&
    scene.resolution.height === resolution.height &&
    scene.resolution.fps === resolution.fps,
    "Inconsistent production metadata."
  );
}

results.sort(
  (a, b) => a.json.sceneOrder - b.json.sceneOrder
);

let expectedStartFrame = 0;

for (let i = 0; i < results.length; i++) {

  const scene = results[i].json;

  requireCheck(
    scene.sceneOrder === i + 1,
    "Invalid or duplicate scene order."
  );

  requireCheck(
    scene.timing.globalStartFrame === expectedStartFrame,
    "Discontinuous production timeline."
  );

  expectedStartFrame += scene.timing.totalFrames;

  requireCheck(
    scene.timing.globalEndFrameExclusive === expectedStartFrame,
    "Invalid global scene end frame."
  );
}

return results;

