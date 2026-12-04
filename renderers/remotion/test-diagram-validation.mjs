
import assert from "node:assert/strict";
import { validateProfessionalScene } from "/tmp/validateScene.mjs";

const BASE = {
  schemaVersion: "2.0",
  productionId: "video-900004",
  sceneId: "S001",
  language: "en",
  title: "Diagram Integration Test",
  resolution: {
    width: 1280,
    height: 720,
    fps: 30
  },
  timing: {
    fps: 30,
    totalFrames: 240
  },
  background: {
    color: "#0B1424",
    grid: true
  },
  layers: [
    {
      id: "D001",
      type: "diagram",
      x: 100,
      y: 100,
      width: 1000,
      height: 500,
      viewBoxWidth: 1000,
      viewBoxHeight: 500,
      startFrame: 0,
      durationInFrames: 240,
      opacity: 1,
      zIndex: 5,
      objects: [
        {
          id: "shaft",
          type: "line",
          stroke: "#38BDF8",
          strokeWidth: 12,
          pivotX: 500,
          pivotY: 250,
          geometry: {
            x1: 500,
            y1: 250,
            x2: 700,
            y2: 250
          },
          keyframes: [
            { at: 0, rotation: 0 },
            { at: 1, rotation: 720 }
          ]
        }
      ]
    }
  ]
};

const tests = [
  {
    name: "Valid native diagram",
    expected: true,
    modify: s => {}
  },
  {
    name: "Diagram outside canvas",
    expected: false,
    modify: s => {
      s.layers[0].width = 2000;
    }
  },
  {
    name: "Diagram exceeds scene duration",
    expected: false,
    modify: s => {
      s.layers[0].durationInFrames = 300;
    }
  },
  {
    name: "Unsupported primitive",
    expected: false,
    modify: s => {
      s.layers[0].objects[0].type = "script";
    }
  },
  {
    name: "Duplicate object IDs",
    expected: false,
    modify: s => {
      const objects = s.layers[0].objects;
      objects.push(structuredClone(objects[0]));
    }
  },
  {
    name: "Duplicate keyframe times",
    expected: false,
    modify: s => {
      s.layers[0].objects[0].keyframes[1].at = 0;
    }
  },
  {
    name: "Unsafe SVG paint reference",
    expected: false,
    modify: s => {
      s.layers[0].objects[0].stroke = "url(#external)";
    }
  },
  {
    name: "Empty diagram",
    expected: false,
    modify: s => {
      s.layers[0].objects = [];
    }
  },
  {
    name: "Existing text layer compatibility",
    expected: true,
    modify: s => {
      s.layers = [
        {
          id: "T001",
          type: "text",
          x: 100,
          y: 100,
          width: 1000,
          text: "Existing text layer",
          fontSize: 48,
          color: "#FFFFFF",
          startFrame: 0,
          durationInFrames: 240
        }
      ];
    }
  },
  {
    name: "Existing arrow layer compatibility",
    expected: true,
    modify: s => {
      s.layers = [
        {
          id: "AR001",
          type: "arrow",
          x1: 100,
          y1: 100,
          x2: 500,
          y2: 400,
          color: "#38BDF8",
          startFrame: 0,
          durationInFrames: 240
        }
      ];
    }
  }
];

let passed = 0;

for (const test of tests) {
  const scene = structuredClone(BASE);
  test.modify(scene);

  const result = validateProfessionalScene(scene);

  assert.equal(
    result.valid,
    test.expected,
    `${test.name}: ${JSON.stringify(result.errors)}`
  );

  console.log(`${test.name}: PASS`);

  if (!result.valid) {
    console.log("  Rejected:", result.errors.join("; "));
  }

  passed++;
}

console.log("========================================");
console.log(`TESTS PASSED: ${passed}/${tests.length}`);
console.log("ALL DIAGRAM INTEGRATION TESTS PASSED");
