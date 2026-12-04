
import fs from "node:fs";
import assert from "node:assert/strict";

const [workflow] = JSON.parse(
  fs.readFileSync("/tmp/workflow-candidate.json", "utf8")
);

const validated = JSON.parse(
  fs.readFileSync("/tmp/n8n-diagram-validated.json", "utf8")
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

// 1. Execute the actual scene splitting node.

const split = await runNode(
  "Split Scenes for Production",
  structuredClone(validated)
);

assert.equal(split.length, 1);

const scene = split[0].json;

assert.equal(scene.productionId, "video-900010");
assert.equal(scene.sceneId, "S001");
assert.equal(scene.requiresExternalAssets, false);

assert.deepEqual(
  scene.layers[0].objects,
  validated[0].json.scenes[0].layers[0].objects
);

console.log("SCENE SPLITTING: PASS");
console.log("DIAGRAM OBJECT PRESERVATION: PASS");
console.log("NO EXTERNAL ASSETS REQUIRED: PASS");

// 2. Simulate a successful narration response.

function makeAudio(duration = 10) {

  return [{
    json: {
      productionId: scene.productionId,
      sceneId: scene.sceneId,
      success: true,
      audioStatus: "GENERATED",
      audioDurationSeconds: duration,
      audioSizeBytes: 100000,
      audioPath: scene.files.audio,
      audioFile: `${scene.sceneId}.mp3`,
      relativeAudioPath:
        `${scene.productionId}/audio/${scene.sceneId}.mp3`,
      voice: "en-US-GuyNeural",
      rate: "+0%",
      pitch: "+0Hz"
    }
  }];
}

async function timeline(audio, scenes = split) {

  return await runNode(
    "Prepare Scene Timeline",
    audio,
    {
      "Split Scenes for Production": scenes
    }
  );
}

// 3. Verify frame calculations.

const prepared = await timeline(makeAudio());

assert.equal(prepared.length, 1);

const timed = prepared[0].json;
const diagram = timed.layers[0];

assert.equal(timed.timing.fps, 30);
assert.equal(timed.timing.audioFrames, 300);
assert.equal(timed.timing.totalFrames, 315);
assert.equal(timed.timing.durationSeconds, 10.5);

assert.equal(timed.timing.globalStartFrame, 0);
assert.equal(timed.timing.globalEndFrameExclusive, 315);

assert.equal(diagram.startFrame, 0);
assert.equal(diagram.durationInFrames, 315);

assert.deepEqual(
  diagram.objects,
  scene.layers[0].objects
);

assert.equal(diagram.viewBoxWidth, 1000);
assert.equal(diagram.viewBoxHeight, 500);

assert.equal(timed.readyForComposition, true);

console.log("FRAME CALCULATION: PASS");
console.log("GLOBAL TIMELINE: PASS");
console.log("KEYFRAME PRESERVATION: PASS");
console.log("VIEWBOX PRESERVATION: PASS");
console.log("READY FOR COMPOSITION: PASS");

// 4. Verify partial diagram visibility.

const partial = structuredClone(split);

partial[0].json.layers[0].startRatio = 0.2;
partial[0].json.layers[0].endRatio = 0.8;

const partialResult = await timeline(
  makeAudio(),
  partial
);

const partialLayer = partialResult[0].json.layers[0];

assert.equal(partialLayer.startFrame, 63);
assert.equal(partialLayer.durationInFrames, 189);

console.log("PARTIAL DIAGRAM TIMING: PASS");

// 5. Verify invalid narration is rejected.

await assert.rejects(
  () => timeline(makeAudio(0)),
  /invalid audio duration/i
);

console.log("INVALID AUDIO DURATION REJECTION: PASS");

const wrongPath = makeAudio();

wrongPath[0].json.audioPath = "/invalid/audio.mp3";

await assert.rejects(
  () => timeline(wrongPath),
  /unexpected audio output path/i
);

console.log("INVALID AUDIO PATH REJECTION: PASS");

await assert.rejects(
  () => timeline([]),
  /count does not match/i
);

console.log("MISSING AUDIO REJECTION: PASS");

// 6. Save the prepared scene for composition testing.

fs.writeFileSync(
  "/tmp/n8n-diagram-timeline.json",
  JSON.stringify(prepared, null, 2)
);

console.log("========================================");
console.log("AUDIO DURATION: 10 seconds");
console.log("SCENE DURATION: 10.5 seconds");
console.log("TOTAL FRAMES: 315");
console.log("TIMELINE OUTPUT SAVED");
console.log("ALL TIMELINE INTEGRATION TESTS PASSED");
console.log("========================================");
