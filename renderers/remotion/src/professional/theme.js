
export const THEME = Object.freeze({
  name: "Engineering Studio",
  version: "2.0.0",

  colors: {
    background: "#05080D",
    backgroundCenter: "#142537",
    surface: "#101C2B",
    surfaceLight: "#1C2D40",
    border: "#263546",

    text: "#F1F5F9",
    textSecondary: "#94A3B8",
    textMuted: "#64748B",

    primary: "#00D9FF",
    accent: "#FFD329",

    lift: "#00D9FF",
    tension: "#00D9FF",

    drag: "#FFD329",
    compression: "#FFD329",

    thrust: "#22C55E",
    weight: "#FF4545",
    velocity: "#438BFF",

    reference: "#E2E8F0",
    warning: "#FFB020",
    success: "#22C55E",
    danger: "#FF4545"
  },

  typography: {
    english: '"Noto Sans", Arial, sans-serif',
    arabic: '"Noto Sans Arabic", sans-serif',
    monospace: '"DejaVu Sans Mono", monospace',

    sizes: {
      chapter: 24,
      title: 64,
      heading: 48,
      definition: 38,
      body: 32,
      label: 30,
      annotation: 24,
      equation: 72,
      subtitle: 42,
      footnote: 20
    },

    weights: {
      regular: 400,
      medium: 500,
      semibold: 600,
      bold: 700
    }
  },

  spacing: {
    safeX: 96,
    safeY: 64,
    xs: 8,
    sm: 16,
    md: 24,
    lg: 40,
    xl: 64
  },

  animation: {
    fast: 0.25,
    normal: 0.5,
    slow: 0.8,
    transition: 0.6,
    stagger: 0.12
  },

  effects: {
    glowOpacity: 0.35,
    glowRadius: 18,
    vignetteOpacity: 0.65,
    textureOpacity: 0.06
  },

  layout: {
    referenceWidth: 1920,
    referenceHeight: 1080,
    headerHeight: 160,
    footerHeight: 180,
    contentGap: 40
  }
});


export const getFontFamily = (language = "en") => {
  return language === "ar"
    ? THEME.typography.arabic
    : THEME.typography.english;
};


export const getTextDirection = (language = "en") => {
  return language === "ar" ? "rtl" : "ltr";
};


export const getForceColor = (type) => {
  return THEME.colors[type] ?? THEME.colors.reference;
};


export const scalePixels = (value, width = 1920) => {
  if (!Number.isFinite(width) || width <= 0) {
    throw new Error("Invalid composition width");
  }

  return value * width / THEME.layout.referenceWidth;
};


export const secondsToFrames = (seconds, fps = 30) => {
  if (!Number.isFinite(seconds) || seconds < 0) {
    throw new Error("Invalid animation duration");
  }

  if (!Number.isFinite(fps) || fps <= 0) {
    throw new Error("Invalid frame rate");
  }

  return Math.round(seconds * fps);
};
