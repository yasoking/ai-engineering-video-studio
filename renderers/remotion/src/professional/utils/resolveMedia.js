import { staticFile } from "remotion";

export const resolveMedia = (src) => {
  if (
    typeof src !== "string" ||
    !/^[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\.[a-zA-Z0-9]+$/.test(src)
  ) {
    throw new Error("Invalid media path");
  }

  if (src.startsWith("professional-assets/")) {
    return `http://127.0.0.1:8001/${src}`;
  }

  if (src.startsWith("narration/")) {
    if (
      !/^narration\/video-\d{1,20}\/S\d{3,12}\.mp3$/.test(src)
    ) {
      throw new Error("Invalid narration path");
    }

    return `http://127.0.0.1:8001/${src}`;
  }

  return staticFile(src);
};