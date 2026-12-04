
import React from "react";
import { Composition, registerRoot } from "remotion";
import { AlphaPreview } from "./AlphaPreview";

const AlphaRoot = () => (
  <Composition
    id="AlphaPreview"
    component={AlphaPreview}
    durationInFrames={90}
    fps={30}
    width={1920}
    height={1080}
  />
);

registerRoot(AlphaRoot);
