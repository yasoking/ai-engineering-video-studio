
import fs from "node:fs";
import assert from "node:assert/strict";

const [original] = JSON.parse(
  fs.readFileSync("/tmp/workflow-original.json", "utf8")
);

const [candidate] = JSON.parse(
  fs.readFileSync("/tmp/workflow-candidate.json", "utf8")
);

const AsyncFunction = Object.getPrototypeOf(
  async function () {}
).constructor;

const NODE_NAME = "Parse and Validate Production JSON";

const oldCode = original.nodes.find(
  n => n.name === NODE_NAME
).parameters.jsCode;

const newCode = candidate.nodes.find(
  n => n.name === NODE_NAME
).parameters.jsCode;

const BASE = {
  schemaVersion: "2.0",
  videoTitle: "Engineering Diagram Integration Test",
  language: "en",
  voice: "en-US-GuyNeural",
  durationMinutes: 0.2,
  quality: "professional",

  resolution: {
    width: 1280,
    height: 720,
    fps: 30
  },

  sources: [],

  scenes: [
    {
      sceneId: "S001",
      title: "Rotating mechanical component",

      narration:
        "The mechanical component rotates around its central axis while the surrounding structure remains stationary.",

      sourceIds: [],

      background: {
        color: "#0B1424",
        grid: true
      },

      assets: [],

      layers: [
        {
          id: "D001",
          type: "diagram",
          x: 100,
          y: 100,
          width: 1000,
          height: 500,
          startRatio: 0,
          endRatio: 1,
          opacity: 1,
          zIndex: 5,
          viewBoxWidth: 1000,
          viewBoxHeight: 500,

          objects: [
            {
              id: "shaft",
              type: "line",

              geometry: {
                x1: 500,
                y1: 250,
                x2: 700,
                y2: 250
              },

              stroke: "#38BDF8",
              strokeWidth: 12,
              pivotX: 500,
              pivotY: 250,

              keyframes: [
                {
                  at: 0,
                  rotation: 0
                },
                {
                  at: 1,
                  rotation: 720
                }
              ]
            }
          ]
        }
      ]
    }
  ]
};

async function execute(data, code = newCode) {

  const input = {
    first: () => ({
      json: {
        "Production JSON": JSON.stringify(data)
      }
    })
  };

  const execution = {
    id: "900010"
  };

  const fn = new AsyncFunction(
    "$input",
    "$execution",
    code
  );

  return await fn(input, execution);
}

let passed = 0;

async function test(
  name,
  modify,
  expected,
  expectedError = "",
  code = newCode
) {

  const data = structuredClone(BASE);

  modify(data);

  let result;
  let failure;

  try {
    result = await execute(data, code);
  } catch (error) {
    failure = error;
  }

  if (expected) {

    assert.equal(
      failure,
      undefined,
      `${name}: ${failure?.message}`
    );

    assert.equal(result.length, 1);
    assert.equal(result[0].json.validation.passed, true);
    assert.equal(result[0].json.productionId, "video-900010");

    assert.deepEqual(
      result[0].json.scenes[0].layers,
      data.scenes[0].layers
    );

  } else {

    assert.ok(
      failure,
      `${name}: expected rejection`
    );

    assert.ok(
      failure.message.includes(expectedError),
      `${name}: unexpected error: ${failure.message}`
    );
  }

  passed++;

  console.log(
    `${name}: ${expected ? "ACCEPTED" : "REJECTED"} — PASS`
  );
}

const layer = d => d.scenes[0].layers[0];

await test(
  "Valid native animated diagram",
  () => {},
  true
);

await test(
  "Diagram exceeds canvas width",
  d => { layer(d).width = 2000; },
  false,
  "position or width"
);

await test(
  "Diagram exceeds canvas height",
  d => { layer(d).height = 700; },
  false,
  "exceeds canvas height"
);

await test(
  "Invalid diagram viewBox",
  d => { layer(d).viewBoxWidth = 0; },
  false,
  "invalid viewBoxWidth"
);

await test(
  "Empty diagram objects",
  d => { layer(d).objects = []; },
  false,
  "requires 1 to 100 diagram objects"
);

await test(
  "Unsupported graphical primitive",
  d => { layer(d).objects[0].type = "script"; },
  false,
  "unsupported diagram primitive"
);

await test(
  "Missing geometry",
  d => { delete layer(d).objects[0].geometry; },
  false,
  "missing diagram geometry"
);

await test(
  "Duplicate object identifiers",
  d => {
    layer(d).objects.push(
      structuredClone(layer(d).objects[0])
    );
  },
  false,
  "duplicate diagram object ID"
);

await test(
  "Invalid keyframe ordering",
  d => {
    layer(d).objects[0].keyframes = [
      { at: 0.8, rotation: 0 },
      { at: 0.2, rotation: 360 }
    ];
  },
  false,
  "invalid keyframe ordering"
);

await test(
  "Invalid keyframe time",
  d => {
    layer(d).objects[0].keyframes[1].at = 1.5;
  },
  false,
  "invalid keyframe ordering"
);

await test(
  "Invalid layer timing",
  d => {
    layer(d).startRatio = 0.9;
    layer(d).endRatio = 0.2;
  },
  false,
  "invalid relative timing"
);

await test(
  "Legacy text layer",
  d => {
    d.quality = "draft";

    d.scenes[0].layers = [
      {
        id: "T001",
        type: "text",
        x: 100,
        y: 100,
        width: 1000,
        text: "Engineering test",
        fontSize: 48,
        color: "#FFFFFF",
        startRatio: 0,
        endRatio: 1
      }
    ];
  },
  true
);

await test(
  "Legacy arrow layer",
  d => {
    d.quality = "draft";

    d.scenes[0].layers = [
      {
        id: "AR001",
        type: "arrow",
        x1: 100,
        y1: 100,
        x2: 500,
        y2: 400,
        color: "#38BDF8",
        startRatio: 0,
        endRatio: 1
      }
    ];
  },
  true
);

await test(
  "Mixed diagram and text layers",
  d => {
    d.scenes[0].layers.push({
      id: "T001",
      type: "text",
      x: 100,
      y: 30,
      width: 1000,
      text: "Rotational motion",
      fontSize: 48,
      color: "#FFFFFF",
      startRatio: 0,
      endRatio: 1
    });
  },
  true
);

await test(
  "Original workflow rejects native diagrams",
  () => {},
  false,
  "unsupported layer type",
  oldCode
);

fs.writeFileSync(
  "/tmp/n8n-diagram-test-production.json",
  JSON.stringify(BASE, null, 2)
);

const validated = await execute(BASE);

fs.writeFileSync(
  "/tmp/n8n-diagram-validated.json",
  JSON.stringify(validated, null, 2)
);

console.log("========================================");
console.log(`TOTAL TESTS PASSED: ${passed}/15`);
console.log("TEST PRODUCTION JSON SAVED");
console.log("VALIDATED PRODUCTION JSON SAVED");
console.log("ALL N8N INPUT VALIDATION TESTS PASSED");
console.log("========================================");
