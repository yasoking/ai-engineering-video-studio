import { validateDiagram } from "./validateDiagram.mjs";
const isObject = value =>
  value !== null &&
  typeof value === "object" &&
  !Array.isArray(value);

const isNumber = value =>
  typeof value === "number" &&
  Number.isFinite(value);

const isInteger = value =>
  Number.isInteger(value);

const isText = value =>
  typeof value === "string" &&
  value.trim().length > 0;

const isColor = value =>
  typeof value === "string" &&
  /^#[0-9a-fA-F]{6}$/.test(value);

const validAssetPath = value =>
  typeof value === "string" &&
  /^[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\.[a-zA-Z0-9]+$/.test(value);

export function validateProfessionalScene(scene) {
  const errors = [];

  const check = (condition, message) => {
    if (!condition) errors.push(message);
  };

  if (!isObject(scene)) {
    return {
      valid: false,
      errors: ["Scene must be an object"],
    };
  }

  check(
    scene.schemaVersion === "2.0",
    "Unsupported schema version"
  );

  check(
    /^video-\d+$/.test(scene.productionId ?? ""),
    "Invalid productionId"
  );

  check(
    /^S\d{3,}$/.test(scene.sceneId ?? ""),
    "Invalid sceneId"
  );

  check(
    ["ar", "en"].includes(scene.language),
    "Unsupported language"
  );

  check(
    isText(scene.title),
    "Missing scene title"
  );

  const resolution = scene.resolution ?? {};
  const timing = scene.timing ?? {};

  check(
    ["1280x720", "1920x1080"].includes(
      `${resolution.width}x${resolution.height}`
    ),
    "Unsupported resolution"
  );

  check(
    [24, 25, 30, 60].includes(resolution.fps),
    "Unsupported FPS"
  );

  check(
    timing.fps === resolution.fps,
    "FPS mismatch"
  );

  check(
    isInteger(timing.totalFrames) &&
    timing.totalFrames > 0 &&
    timing.totalFrames <= 36000,
    "Invalid total frame count"
  );

  if (scene.background !== undefined) {
    check(
      isObject(scene.background),
      "Invalid background"
    );

    if (isObject(scene.background)) {
      if (scene.background.color !== undefined) {
        check(
          isColor(scene.background.color),
          "Invalid background color"
        );
      }

      for (const key of ["grid", "gradient"]) {
        if (scene.background[key] !== undefined) {
          check(
            typeof scene.background[key] === "boolean",
            `Invalid background ${key}`
          );
        }
      }
    }
  }

  check(
    Array.isArray(scene.layers) &&
    scene.layers.length > 0 &&
    scene.layers.length <= 100,
    "Scene requires 1 to 100 layers"
  );

  const ids = new Set();

  for (const [index, layer] of (
    Array.isArray(scene.layers) ? scene.layers : []
  ).entries()) {

    const prefix = `Layer ${index + 1}`;

    if (!isObject(layer)) {
      errors.push(`${prefix}: Invalid object`);
      continue;
    }

    check(
      typeof layer.id === "string" &&
      /^[a-zA-Z0-9_-]{1,64}$/.test(layer.id),
      `${prefix}: Invalid ID`
    );

    check(
      !ids.has(layer.id),
      `${prefix}: Duplicate ID`
    );

    ids.add(layer.id);

    check(
      ["video", "image", "text", "arrow", "diagram"].includes(layer.type),
      `${prefix}: Unsupported type`
    );

    const start = layer.startFrame ?? 0;
    const duration = layer.durationInFrames;

    check(
      isInteger(start) && start >= 0,
      `${prefix}: Invalid start frame`
    );

    check(
      isInteger(duration) && duration > 0,
      `${prefix}: Invalid duration`
    );

    check(
      start + duration <= timing.totalFrames,
      `${prefix}: Exceeds scene duration`
    );

    const fadeIn = layer.fadeInFrames ?? 0;
    const fadeOut = layer.fadeOutFrames ?? 0;

    check(
      isInteger(fadeIn) &&
      isInteger(fadeOut) &&
      fadeIn >= 0 &&
      fadeOut >= 0 &&
      fadeIn + fadeOut <= duration,
      `${prefix}: Invalid fade timing`
    );

    const opacity = layer.opacity ?? 1;

    check(
      isNumber(opacity) &&
      opacity >= 0 &&
      opacity <= 1,
      `${prefix}: Invalid opacity`
    );

    if (layer.zIndex !== undefined) {
      check(
        isInteger(layer.zIndex) &&
        layer.zIndex >= 0 &&
        layer.zIndex <= 1000,
        `${prefix}: Invalid zIndex`
      );
    }

    if (["video", "image", "text", "diagram"].includes(layer.type)) {
      const x = layer.x ?? 0;
      const y = layer.y ?? 0;

      check(
        isNumber(x) && x >= 0 &&
        x < resolution.width,
        `${prefix}: Invalid X position`
      );

      check(
        isNumber(y) && y >= 0 &&
        y < resolution.height,
        `${prefix}: Invalid Y position`
      );

      check(
        isNumber(layer.width) &&
        layer.width > 0 &&
        x + layer.width <= resolution.width,
        `${prefix}: Invalid width`
      );

      if (layer.type !== "text") {
        check(
          isNumber(layer.height) &&
          layer.height > 0 &&
          y + layer.height <= resolution.height,
          `${prefix}: Invalid height`
        );
      }
    }

    if (["video", "image"].includes(layer.type)) {
      check(
        validAssetPath(layer.src),
        `${prefix}: Invalid asset path`
      );

      const extension = String(layer.src ?? "")
        .split(".").pop().toLowerCase();

      const allowed = layer.type === "video"
        ? ["mp4", "webm"]
        : ["png", "jpg", "jpeg", "webp"];

      check(
        allowed.includes(extension),
        `${prefix}: Unsupported asset format`
      );

      check(
        ["contain", "cover", "fill"].includes(
          layer.fit ?? "contain"
        ),
        `${prefix}: Invalid fit mode`
      );

      if (layer.transparent !== undefined) {
        check(
          typeof layer.transparent === "boolean",
          `${prefix}: Invalid transparency flag`
        );
      }

      if (layer.transparent === true &&
          layer.type === "video") {
        check(
          extension === "webm",
          `${prefix}: Transparent video must use WebM`
        );
      }

      if (layer.type === "video") {
        const rate = layer.playbackRate ?? 1;
        const offset = layer.sourceStartFrame ?? 0;
        const mode = layer.playbackMode ?? "normal";
        const sourceDuration = layer.sourceDurationSeconds;

        check(
          ["normal", "hold", "stretch", "loop"].includes(mode),
          `${prefix}: Invalid playback mode`
        );

        check(
          isNumber(rate) && rate >= 0.25 && rate <= 4,
          `${prefix}: Invalid playback rate`
        );

        check(
          isInteger(offset) && offset >= 0,
          `${prefix}: Invalid source start frame`
        );

        if (
          mode !== "normal" ||
          sourceDuration !== undefined
        ) {
          check(
            isNumber(sourceDuration) &&
            sourceDuration > 0 &&
            sourceDuration <= 3600,
            `${prefix}: Invalid source duration`
          );

          if (
            isNumber(sourceDuration) &&
            isInteger(offset) &&
            isNumber(resolution.fps) &&
            resolution.fps > 0
          ) {
            check(
              offset / resolution.fps < sourceDuration,
              `${prefix}: Source offset exceeds media duration`
            );
          }
        }

        if (mode !== "normal") {
          check(
            offset === 0,
            `${prefix}: Advanced playback requires zero source offset`
          );
        }

        if (mode === "hold" || mode === "loop") {
          check(
            rate === 1,
            `${prefix}: Hold and loop require playbackRate 1`
          );
        }

        if (
          mode === "stretch" &&
          isNumber(sourceDuration) &&
          isNumber(resolution.fps) &&
          resolution.fps > 0 &&
          isInteger(duration) &&
          duration > 0
        ) {
          const expectedRate =
            sourceDuration / (duration / resolution.fps);

          check(
            Math.abs(rate - expectedRate) <= 0.000001,
            `${prefix}: Stretch playback rate mismatch`
          );
        }
      }
    }
if (layer.type === "diagram") {
  const diagramResult = validateDiagram(layer);

  for (const message of diagramResult.errors) {
    errors.push(`${prefix}: ${message}`);
  }
}
    if (layer.type === "text") {
      check(
        isText(layer.text) && layer.text.length <= 2000,
        `${prefix}: Invalid text`
      );

      const fontSize = layer.fontSize ?? 48;

      check(
        isNumber(fontSize) &&
        fontSize >= 12 &&
        fontSize <= 200,
        `${prefix}: Invalid font size`
      );

      check(
        ["left", "center", "right"].includes(
          layer.align ?? "left"
        ),
        `${prefix}: Invalid text alignment`
      );

      check(
        ["rtl", "ltr"].includes(
          layer.direction ??
          (scene.language === "ar" ? "rtl" : "ltr")
        ),
        `${prefix}: Invalid text direction`
      );

      check(
        isColor(layer.color ?? "#F1F5F9"),
        `${prefix}: Invalid text color`
      );
    }

    if (layer.type === "arrow") {
      for (const key of ["x1", "x2", "y1", "y2"]) {
        const limit = key.startsWith("x")
          ? resolution.width
          : resolution.height;

        check(
          isNumber(layer[key]) &&
          layer[key] >= 0 &&
          layer[key] <= limit,
          `${prefix}: Invalid ${key}`
        );
      }

      check(
        layer.x1 !== layer.x2 ||
        layer.y1 !== layer.y2,
        `${prefix}: Zero-length arrow`
      );

      check(
        isColor(layer.color ?? "#00D9FF"),
        `${prefix}: Invalid arrow color`
      );

      const growth = layer.growthFrames ?? 15;

      check(
        isInteger(growth) &&
        growth >= 0 &&
        growth <= duration,
        `${prefix}: Invalid arrow growth timing`
      );
    }
  }

  if (scene.audio !== undefined && scene.audio !== null) {
    const audio = scene.audio;

    if (!isObject(audio)) {
      errors.push("Invalid audio configuration");
    } else {
      check(
        validAssetPath(audio.src) &&
        /\.(mp3|wav|m4a)$/i.test(audio.src),
        "Invalid narration path"
      );

      const volume = audio.volume ?? 1;
      const start = audio.startFrame ?? 0;

      check(
        isNumber(volume) && volume >= 0 && volume <= 1,
        "Invalid audio volume"
      );

      check(
        isInteger(start) &&
        start >= 0 &&
        start < timing.totalFrames,
        "Invalid audio start frame"
      );
    }
  }

  return {
    valid: errors.length === 0,
    errors,
    layerCount: Array.isArray(scene.layers)
      ? scene.layers.length
      : 0,
  };
}
