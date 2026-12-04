
import React from "react";
import { Composition } from "remotion";
import { EngineeringScene } from "./templates/EngineeringScene";
import { UniversalScene } from "./professional/UniversalScene";
import { validateProfessionalScene } from "./professional/utils/validateScene.mjs";

const professionalDefaults = {
  schemaVersion: "2.0",
  productionId: "video-900003",
  sceneId: "S001",
  language: "en",
  title: "Aircraft Wing Structure",

  resolution: {
    width: 1920,
    height: 1080,
    fps: 30,
  },

  timing: {
    totalFrames: 90,
    fps: 30,
  },

  background: {
    color: "#0B1424",
    grid: true,
    gradient: true,
  },

  layers: [
    {
      id: "wing",
      type: "video",
      src: "integration/wing_transparent.webm",
      transparent: true,
      x: 200,
      y: 180,
      width: 1520,
      height: 720,
      startFrame: 0,
      durationInFrames: 90,
      fadeInFrames: 0,
      fadeOutFrames: 0,
      opacity: 1,
      fit: "contain",
      zIndex: 1,
    },
    {
      id: "heading",
      type: "text",
      text: "Aircraft Wing Structure",
      x: 90,
      y: 60,
      width: 1740,
      fontSize: 64,
      color: "#F1F5F9",
      align: "left",
      startFrame: 0,
      durationInFrames: 90,
      fadeInFrames: 10,
      zIndex: 10,
    },
  ],
};

const calculateProfessionalMetadata = ({ props }) => {
  const validation = validateProfessionalScene(props);

  if (!validation.valid) {
    throw new Error(
      "Professional scene validation failed: " +
      validation.errors.join("; ")
    );
  }

  return {
    durationInFrames: props.timing.totalFrames,
    fps: props.resolution.fps,
    width: props.resolution.width,
    height: props.resolution.height,
  };
};

export const RemotionRoot = () => {
  return (
    <>
      <Composition
        id="EngineeringScene"
        component={EngineeringScene}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          title: "Introduction to Airfoils",
          language: "en",
          visualConcept: "Airfoil visualization",
          visualData: {},
          timing: {
            totalFrames: 150,
            fps: 30,
          },
          resolution: {
            width: 1920,
            height: 1080,
            fps: 30,
          },
        }}
        calculateMetadata={({ props }) => ({
          durationInFrames: props.timing.totalFrames,
          fps: props.resolution.fps,
          width: props.resolution.width,
          height: props.resolution.height,
        })}
      />

      <Composition
        id="ProfessionalScene"
        component={UniversalScene}
        durationInFrames={90}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={professionalDefaults}
        calculateMetadata={calculateProfessionalMetadata}
      />
    </>
  );
};
