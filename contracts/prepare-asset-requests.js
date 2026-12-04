// =====================================================
// PROFESSIONAL V2 - PREPARE ASSET REQUESTS
// =====================================================

const scenes = $input.all();

// 1. Rendering quality profiles

const profiles = {

  blender: {

    draft: {
      width: 1280,
      height: 720,
      fps: 30
    },

    standard: {
      width: 1280,
      height: 720,
      fps: 30
    },

    professional: {
      width: 1920,
      height: 1080,
      fps: 30
    },

    premium: {
      width: 1920,
      height: 1080,
      fps: 60
    }

  },

  manim: {

    draft: {
      width: 1280,
      height: 720,
      fps: 24
    },

    standard: {
      width: 1280,
      height: 720,
      fps: 30
    },

    professional: {
      width: 1920,
      height: 1080,
      fps: 30
    },

    premium: {
      width: 1920,
      height: 1080,
      fps: 60
    }

  }

};

// 2. Initialize request collection

const requests = [];
const assetKeys = new Set();

if (scenes.length === 0) {
  throw new Error("No prepared scenes found.");
}

// 3. Process each scene

for (
  let sceneIndex = 0;
  sceneIndex < scenes.length;
  sceneIndex++
) {

  const scene = scenes[sceneIndex].json;

  const key =
    `${scene.productionId}:${scene.sceneId}`;

  if (
    scene.schemaVersion !== "2.0" ||
    scene.audioStatus !== "GENERATED" ||
    !scene.timing
  ) {
    throw new Error(
      `${key}: scene timeline is not ready.`
    );
  }

  if (!Array.isArray(scene.assets)) {
    throw new Error(
      `${key}: invalid assets array.`
    );
  }

  // 4. Preserve Remotion-only scenes

  if (scene.assets.length === 0) {

    requests.push({

      json: {

        productionId: scene.productionId,

        sceneId: scene.sceneId,

        sceneOrder: scene.sceneOrder,

        engine: "none",

        requestType: "SKIP_ASSET_GENERATION",

        assetStatus: "NOT_REQUIRED",

        readyForComposition: true

      },

      pairedItem: {
        item: sceneIndex
      }

    });

    continue;

  }

  // 5. Create independent asset requests

  for (const asset of scene.assets) {

    const assetKey =
      `${key}:${asset.assetId}`;

    if (assetKeys.has(assetKey)) {
      throw new Error(
        `Duplicate asset request: ${assetKey}`
      );
    }

    assetKeys.add(assetKey);

    const engine = asset.engine;

    if (!["blender", "manim"].includes(engine)) {
      throw new Error(
        `${assetKey}: unsupported engine.`
      );
    }

    const profile =
      profiles[engine][scene.quality];

    if (!profile) {
      throw new Error(
        `${assetKey}: invalid quality profile.`
      );
    }

    const usage = scene.assetUsage.find(
      item => item.assetId === asset.assetId
    );

    if (!usage) {
      throw new Error(
        `${assetKey}: missing asset usage.`
      );
    }

    // 6. Preserve requested animation duration

    const duration =
      asset.animation.durationSeconds;

    if (
      !Number.isFinite(duration) ||
      duration < 1 ||
      duration > 60
    ) {
      throw new Error(
        `${assetKey}: invalid animation duration.`
      );
    }

    const expectedFrames = Math.ceil(
      duration * profile.fps
    );

    // 7. Construct engine API payload

    const payload = {

      productionId: scene.productionId,

      sceneId: scene.sceneId,

      assetId: asset.assetId,

      template: asset.template,

      transparent: true,

      resolution: {
        ...profile
      },

      animation: {
        ...asset.animation
      }

    };

    if (engine === "blender") {

      if (!["wing", "universal"].includes(asset.template)) {
        throw new Error(
          `${assetKey}: unsupported Blender template.`
        );
      }

      payload.quality = scene.quality;

      payload.geometry = asset.geometry;

    }

    if (engine === "manim") {

      payload.language = scene.language;

      if (asset.template === "equation") {

        payload.equations = asset.equations;

      } else if (asset.template === "graph") {

        payload.graph = asset.graph;

      } else {

        throw new Error(
          `${assetKey}: unsupported Manim template.`
        );

      }

    }

    // 8. Define expected output paths

    const relativeAssetPath =
      `professional-assets/` +
      `${scene.productionId}/` +
      `${scene.sceneId}/` +
      `${asset.assetId}.webm`;

    // 9. Return complete request package

    requests.push({

      json: {

        productionId: scene.productionId,

        sceneId: scene.sceneId,

        sceneOrder: scene.sceneOrder,

        assetId: asset.assetId,

        engine,

        template: asset.template,

        quality: scene.quality,

        requestType: "GENERATE_ASSET",

        assetKey,

        payload,

        expected: {

          codec: "vp9",

          transparent: true,

          width: profile.width,

          height: profile.height,

          fps: profile.fps,

          totalFrames: expectedFrames,

          durationSeconds:
            expectedFrames / profile.fps,

          assetPath:
            `/output/${relativeAssetPath}`,

          relativeAssetPath

        },

        usage: {

          ...usage,

          sceneFps: scene.timing.fps,

          sceneTotalFrames:
            scene.timing.totalFrames

        },

        assetStatus: "READY_FOR_RENDERING",

        readyForComposition: false

      },

      pairedItem: {
        item: sceneIndex
      }

    });

  }

}

// 10. Verify request collection

if (requests.length === 0) {
  throw new Error(
    "No asset requests or scene placeholders generated."
  );
}

return requests;

