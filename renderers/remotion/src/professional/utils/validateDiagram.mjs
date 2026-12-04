
const TYPES = [
  "rect", "circle", "ellipse", "line",
  "polygon", "polyline", "path", "text"
];

const EASINGS = [
  "linear", "easeIn", "easeOut", "easeInOut"
];

const isObject = v =>
  v !== null && typeof v === "object" &&
  !Array.isArray(v);

const number = (v, min, max) =>
  typeof v === "number" &&
  Number.isFinite(v) &&
  v >= min && v <= max;

const integer = (v, min, max) =>
  Number.isInteger(v) && v >= min && v <= max;

const color = v =>
  typeof v === "string" &&
  /^(none|#[0-9a-fA-F]{6})$/.test(v);

const identifier = v =>
  typeof v === "string" &&
  /^[A-Za-z0-9_-]{1,64}$/.test(v);

const ANIMATION_LIMITS = {
  translateX: [-10000, 10000],
  translateY: [-10000, 10000],
  rotation: [-36000, 36000],
  scale: [0, 20],
  opacity: [0, 1],
  draw: [0, 1]
};

const GEOMETRY = {
  rect: ["x", "y", "width", "height", "rx"],
  circle: ["cx", "cy", "r"],
  ellipse: ["cx", "cy", "rx", "ry"],
  line: ["x1", "y1", "x2", "y2"],
  polygon: ["points"],
  polyline: ["points"],
  path: ["d"],
  text: [
    "x", "y", "text", "fontSize",
    "fontWeight", "textAnchor", "direction"
  ]
};

export function validateDiagram(layer) {
  const errors = [];

  const check = (ok, message) => {
    if (!ok) errors.push(message);
  };

  const allowedKeys = (obj, keys, prefix) => {
    for (const key of Object.keys(obj)) {
      check(
        keys.includes(key),
        `${prefix}: Unsupported property ${key}`
      );
    }
  };

  if (!isObject(layer)) {
    return {
      valid: false,
      errors: ["Diagram must be an object"]
    };
  }

  check(
    number(layer.viewBoxWidth ?? 1000, 1, 10000),
    "Invalid viewBoxWidth"
  );

  check(
    number(layer.viewBoxHeight ?? 600, 1, 10000),
    "Invalid viewBoxHeight"
  );

  if (
    !Array.isArray(layer.objects) ||
    layer.objects.length < 1 ||
    layer.objects.length > 100
  ) {
    return {
      valid: false,
      errors: [...errors, "Diagram requires 1 to 100 objects"]
    };
  }

  const ids = new Set();

  for (const [index, object] of layer.objects.entries()) {
    const p = `Object ${index + 1}`;

    if (!isObject(object)) {
      errors.push(`${p}: Invalid object`);
      continue;
    }

    allowedKeys(object, [
      "id", "type", "geometry",
      "fill", "stroke", "strokeWidth",
      "opacity", "zIndex",
      "pivotX", "pivotY",
      "startRatio", "endRatio",
      "keyframes"
    ], p);

    check(identifier(object.id), `${p}: Invalid ID`);
    check(!ids.has(object.id), `${p}: Duplicate ID`);
    ids.add(object.id);

    if (!TYPES.includes(object.type)) {
      errors.push(`${p}: Unsupported primitive`);
      continue;
    }

    for (const key of ["fill", "stroke"]) {
      if (object[key] !== undefined) {
        check(color(object[key]), `${p}: Invalid ${key}`);
      }
    }

    check(
      number(object.strokeWidth ?? 3, 0, 100),
      `${p}: Invalid strokeWidth`
    );

    check(
      number(object.opacity ?? 1, 0, 1),
      `${p}: Invalid opacity`
    );

    check(
      integer(object.zIndex ?? 0, 0, 1000),
      `${p}: Invalid zIndex`
    );

    for (const key of ["pivotX", "pivotY"]) {
      check(
        number(object[key] ?? 0, -10000, 10000),
        `${p}: Invalid ${key}`
      );
    }

    const start = object.startRatio ?? 0;
    const end = object.endRatio ?? 1;

    check(
      number(start, 0, 1) &&
      number(end, 0, 1) &&
      start < end,
      `${p}: Invalid visibility interval`
    );

    const g = object.geometry;

    if (!isObject(g)) {
      errors.push(`${p}: Missing geometry`);
      continue;
    }

    allowedKeys(g, GEOMETRY[object.type], `${p}.geometry`);

    const coordinate = key => check(
      number(g[key], -10000, 10000),
      `${p}: Invalid geometry.${key}`
    );

    const positive = key => check(
      number(g[key], 0.001, 10000),
      `${p}: Invalid geometry.${key}`
    );

    switch (object.type) {
      case "rect":
        coordinate("x");
        coordinate("y");
        positive("width");
        positive("height");

        check(
          number(g.rx ?? 0, 0, 10000),
          `${p}: Invalid corner radius`
        );
        break;

      case "circle":
        coordinate("cx");
        coordinate("cy");
        positive("r");
        break;

      case "ellipse":
        coordinate("cx");
        coordinate("cy");
        positive("rx");
        positive("ry");
        break;

      case "line":
        for (const key of ["x1", "y1", "x2", "y2"]) {
          coordinate(key);
        }

        check(
          g.x1 !== g.x2 || g.y1 !== g.y2,
          `${p}: Zero-length line`
        );
        break;

      case "polygon":
      case "polyline": {
        const minimum = object.type === "polygon" ? 3 : 2;

        check(
          Array.isArray(g.points) &&
          g.points.length >= minimum &&
          g.points.length <= 500 &&
          g.points.every(point =>
            Array.isArray(point) &&
            point.length === 2 &&
            point.every(v => number(v, -10000, 10000))
          ),
          `${p}: Invalid point array`
        );
        break;
      }

      case "path":
        check(
          typeof g.d === "string" &&
          g.d.length <= 10000 &&
          /^[Mm][MmZzLlHhVvCcSsQqTtAaEe0-9.,+\s-]*$/.test(
            g.d.trim()
          ),
          `${p}: Invalid SVG path data`
        );
        break;

      case "text":
        coordinate("x");
        coordinate("y");

        check(
          typeof g.text === "string" &&
          g.text.trim().length > 0 &&
          g.text.length <= 500,
          `${p}: Invalid text`
        );

        check(
          number(g.fontSize ?? 32, 8, 200),
          `${p}: Invalid fontSize`
        );

        check(
          integer(g.fontWeight ?? 500, 100, 900),
          `${p}: Invalid fontWeight`
        );

        check(
          ["start", "middle", "end"].includes(
            g.textAnchor ?? "middle"
          ),
          `${p}: Invalid textAnchor`
        );

        check(
          ["ltr", "rtl"].includes(g.direction ?? "ltr"),
          `${p}: Invalid text direction`
        );
        break;
    }

    const frames = object.keyframes ?? [];

    if (!Array.isArray(frames) || frames.length > 100) {
      errors.push(`${p}: Invalid keyframe array`);
      continue;
    }

    let previous = -1;

    for (const [i, frame] of frames.entries()) {
      const f = `${p}.keyframes[${i}]`;

      if (!isObject(frame)) {
        errors.push(`${f}: Invalid keyframe`);
        continue;
      }

      allowedKeys(frame, [
        "at", "easing",
        ...Object.keys(ANIMATION_LIMITS)
      ], f);

      check(
        number(frame.at, 0, 1) && frame.at > previous,
        `${f}: Keyframe times must be strictly increasing`
      );

      previous = frame.at;

      check(
        EASINGS.includes(frame.easing ?? "linear"),
        `${f}: Invalid easing`
      );

      const properties = Object.keys(ANIMATION_LIMITS)
        .filter(key => frame[key] !== undefined);

      check(
        properties.length > 0,
        `${f}: Missing animation properties`
      );

      for (const key of properties) {
        const [min, max] = ANIMATION_LIMITS[key];

        check(
          number(frame[key], min, max),
          `${f}: Invalid ${key}`
        );

        if (object.type === "text" && key === "draw") {
          errors.push(`${f}: Text does not support draw`);
        }
      }
    }
  }

  return {
    valid: errors.length === 0,
    errors
  };
}
