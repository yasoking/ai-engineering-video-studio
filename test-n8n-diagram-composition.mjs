
import fs from "node:fs";
import assert from "node:assert/strict";

import {
  validateProfessionalScene
} from "/app/src/professional/utils/validateScene.mjs";

const [workflow] = JSON.parse(
  fs.readFileSync("/tmp/workflow-candidate.json", "utf8")
);

const prepared = JSON.parse(
  fs.readFileSync("/tmp/n8n-diagram-timeline.json", "utf8")
);

const AsyncFunction = Object.getPrototypeOf(
  async function () {}
).constructor;

async function runNode(name, items, previous = {}) {

  const node = workflow.nodes.find(
    n => n.name === name
  );

  assert.ok(node, `Missing node: ${name}`);

  const input = {
    all: () => items,
    first: () => items[0]
  };

  const lookup = name => {

    assert.ok(
      previous[name],
      `Missing simulated node output: ${name}`
    );

    return {
      all: () => previous[name],
      first: () => previous[name][0]
    };
  };

  const fn = new AsyncFunction(
    "$input",
    "$",
    "$execution",
    node.parameters.jsCode
  );

  return await fn(
    input,
    lookup,
    { id: "900010" }
  );
}

// 1. Generate asset requests.

const requests = await runNode(
  "Prepare Asset Requests",
  structuredClone(prepared)
);

assert.equal(requests.length, 1);

const request = requests[0].json;

assert.equal(request.engine, "none");

assert.equal(
  request.requestType,
  "SKIP_ASSET_GENERATION"
);

assert.equal(
  request.assetKey,
  "video-900010:S001:__SKIP__"
);

assert.equal(request.assetId, null);

console.log("NATIVE DIAGRAM ASSET ROUTING: PASS");
console.log("SKIP ASSET KEY GENERATION: PASS");

// 2. Execute the asset-skipping branch.

const skipped = await runNode(
  "Skip Asset Generation",
  requests
);

assert.equal(skipped.length, 1);

assert.equal(
  skipped[0].json.assetStatus,
  "SKIPPED"
);

assert.equal(
  skipped[0].json.assetKey,
  request.assetKey
);

assert.equal(
  skipped[0].json.assetValidation.passed,
  true
);

assert.equal(
  skipped[0].json.generatedAsset,
  null
);

console.log("ASSET SKIPPING: PASS");
console.log("SKIP IDENTIFIER PRESERVATION: PASS");

// 3. Collect generated assets.

const previous = {
  "Prepare Asset Requests": requests,
  "Prepare Scene Timeline": prepared
};

const collected = await runNode(
  "Collect Generated Assets",
  skipped,
  previous
);

assert.equal(collected.length, 1);

const collectedScene = collected[0].json;

assert.deepEqual(
  collectedScene.generatedAssets,
  []
);

assert.equal(
  collectedScene.assetCollection.totalExpected,
  0
);

assert.equal(
  collectedScene.assetCollection.totalGenerated,
  0
);

assert.equal(
  collectedScene.assetCollection.allAssetsValidated,
  true
);

assert.equal(
  collectedScene.readyForComposition,
  true
);

assert.deepEqual(
  collectedScene.layers,
  prepared[0].json.layers
);

console.log("ASSET COLLECTION: PASS");
console.log("ZERO EXTERNAL ASSETS: PASS");
console.log("DIAGRAM DATA PRESERVATION: PASS");

// 4. Build the actual Remotion composition.

const built = await runNode(
  "Build Remotion Composition",
  structuredClone(collected)
);

assert.equal(built.length, 1);

const composition = built[0].json.composition;

assert.ok(composition);

assert.equal(
  composition.productionId,
  "video-900010"
);

assert.equal(composition.sceneId, "S001");
assert.equal(composition.resolution.width, 1280);
assert.equal(composition.resolution.height, 720);
assert.equal(composition.resolution.fps, 30);
assert.equal(composition.timing.totalFrames, 315);

const diagram = composition.layers.find(
  layer => layer.type === "diagram"
);

assert.ok(diagram);

const originalDiagram =
  prepared[0].json.layers[0];

for (const property of [
  "id",
  "x",
  "y",
  "width",
  "height",
  "viewBoxWidth",
  "viewBoxHeight",
  "startFrame",
  "durationInFrames"
]) {

  assert.deepEqual(
    diagram[property],
    originalDiagram[property],
    `Diagram property changed: ${property}`
  );
}

assert.deepEqual(
  diagram.objects,
  originalDiagram.objects
);

assert.equal(
  diagram.objects[0].keyframes[1].rotation,
  720
);

assert.equal(
  composition.audio.src,
  "narration/video-900010/S001.mp3"
);

console.log("COMPOSITION BUILDING: PASS");
console.log("DIAGRAM GEOMETRY: PASS");
console.log("ANIMATION KEYFRAMES: PASS");
console.log("COMPOSITION AUDIO REFERENCE: PASS");

// 5. Validate using the actual Remotion validator.

const validation =
  validateProfessionalScene(composition);

assert.equal(
  validation.valid,
  true,
  JSON.stringify(validation.errors, null, 2)
);

console.log("REMOTION RUNTIME VALIDATION: PASS");

// 6. Verify missing asset results are rejected.

await assert.rejects(
  () => runNode(
    "Collect Generated Assets",
    [],
    previous
  )
);

console.log("MISSING ASSET RESULT REJECTION: PASS");

// 7. Verify an invalid skip engine is rejected.

const invalidSkip = structuredClone(requests);

invalidSkip[0].json.engine = "blender";

await assert.rejects(
  () => runNode(
    "Skip Asset Generation",
    invalidSkip
  ),
  /unexpected engine/i
);

console.log("INVALID SKIP ENGINE REJECTION: PASS");

// 8. Verify invalid diagram dimensions are rejected.

const invalidComposition =
  structuredClone(composition);

invalidComposition.layers.find(
  layer => layer.type === "diagram"
).width = 3000;

assert.equal(
  validateProfessionalScene(
    invalidComposition
  ).valid,
  false
);

console.log("INVALID COMPOSITION REJECTION: PASS");

// 9. Save the actual workflow-generated composition.

fs.writeFileSync(
  "/tmp/n8n-diagram-composition.json",
  JSON.stringify(composition, null, 2)
);

fs.writeFileSync(
  "/tmp/n8n-diagram-built-scenes.json",
  JSON.stringify(built, null, 2)
);

console.log("========================================");
console.log("EXTERNAL ASSET REQUESTS: 0");
console.log("SKIP PLACEHOLDERS: 1");
console.log("GENERATED EXTERNAL ASSETS: 0");
console.log("NATIVE DIAGRAM LAYERS: 1");
console.log("COMPOSITION FRAMES: 315");
console.log("RUNTIME VALIDATION: PASSED");
console.log("COMPOSITION JSON SAVED");
console.log("ALL COMPOSITION INTEGRATION TESTS PASSED");
console.log("========================================");
