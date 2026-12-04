
import fs from "node:fs";
import assert from "node:assert/strict";

const workflow = JSON.parse(
  fs.readFileSync(
    "/tmp/workflow-educational.json",
    "utf8"
  )
)[0];

const node = workflow.nodes.find(
  n => n.name === "Normalize Production JSON"
);

assert.ok(node, "Normalizer node missing");

const AsyncFunction =
  Object.getPrototypeOf(
    async function () {}
  ).constructor;

const normalize = new AsyncFunction(
  "$input",
  node.parameters.jsCode
);

const narration =
  "يَعْمَلُ الْمُتَحَكِّمُ عَلَى تَصْحِيحِ الْخَطَإِ.";

const production = {
  schemaVersion: "2.0",
  videoTitle: "نِظَامُ التَّحَكُّمِ",
  language: "ar",
  voice: "ar-SA-HamedNeural",
  durationMinutes: 1,
  quality: "professional",

  resolution: {
    width: 1920,
    height: 1080,
    fps: 30
  },

  sources: [],

  scenes: [
    {
      sceneId: "S001",
      title: "إِشَارَةُ الْخَطَأِ",
      narration,
      sourceIds: [],
      assets: [],

      layers: [
        {
          id: "T001",
          type: "text",
          text: "سُرْعَةُ الْمُحَرِّكِ",
          x: 100,
          y: 100,
          width: 800,
          fontSize: 48,
          startRatio: 0,
          endRatio: 1
        },

        {
          id: "D001",
          type: "diagram",
          x: 100,
          y: 200,
          width: 1600,
          height: 700,
          startRatio: 0,
          endRatio: 1,

          objects: [
            {
              id: "label",
              type: "text",
              geometry: {
                x: 200,
                y: 100,
                text: "الْقِيمَةُ الْمَطْلُوبَةُ"
              }
            },
            {
              id: "equation",
              type: "text",
              geometry: {
                x: 200,
                y: 200,
                text: "e(t) = r(t) − y(t)"
              }
            },
            {
              id: "hamza",
              type: "text",
              geometry: {
                x: 200,
                y: 300,
                text: "أَ إِ آ ؤُ ئِ ة"
              }
            },
            {
              id: "circle",
              type: "circle",
              geometry: {
                cx: 500,
                cy: 300,
                r: 80
              },
              keyframes: [
                { at: 0, rotation: 0 },
                { at: 1, rotation: 360 }
              ]
            }
          ]
        }
      ]
    }
  ]
};

async function run(data) {
  const result = await normalize({
    all: () => [
      {
        json: {
          success: true,
          parseStatus: "PASSED",
          parserVersion: "1.0.0",
          readyForNormalization: true,
          readyForRendering: false,
          production: data
        }
      }
    ]
  });

  return {
    data: JSON.parse(
      result[0].json["Production JSON"]
    ),
    report: result[0].json.normalizationReport
  };
}

let count = 0;

function check(name, fn) {
  fn();
  count++;
  console.log("PASS: " + name);
}

const original = structuredClone(production);
const result = await run(production);

const data = result.data;
const scene = data.scenes[0];
const objects = scene.layers[1].objects;

check("Production title cleaned", () => {
  assert.equal(
    data.videoTitle,
    "نظام التحكم"
  );
});

check("Scene title cleaned", () => {
  assert.equal(
    scene.title,
    "إشارة الخطأ"
  );
});

check("Text layer cleaned", () => {
  assert.equal(
    scene.layers[0].text,
    "سرعة المحرك"
  );
});

check("Diagram label cleaned", () => {
  assert.equal(
    objects[0].geometry.text,
    "القيمة المطلوبة"
  );
});

check("Narration preserved exactly", () => {
  assert.equal(scene.narration, narration);
});

check("Mathematical notation preserved", () => {
  assert.equal(
    objects[1].geometry.text,
    "e(t) = r(t) − y(t)"
  );
});

check("Arabic Hamza and letters preserved", () => {
  assert.equal(
    objects[2].geometry.text,
    "أ إ آ ؤ ئ ة"
  );
});

check("Animation keyframes unchanged", () => {
  assert.deepEqual(
    objects[3].keyframes,
    original.scenes[0].layers[1].objects[3].keyframes
  );
});

check("Geometry unchanged", () => {
  assert.deepEqual(
    objects[3].geometry,
    original.scenes[0].layers[1].objects[3].geometry
  );
});

check("Original input not mutated", () => {
  assert.deepEqual(production, original);
});

check("Typography corrections recorded", () => {
  const corrections =
    result.report.corrections.filter(
      c => c.action === "VISUAL_TASHKEEL_REMOVED"
    );

  assert.equal(corrections.length, 5);
});

const second = await run(data);

check("Normalization is idempotent", () => {
  assert.deepEqual(second.data, data);

  assert.equal(
    second.report.corrections.filter(
      c => c.action === "VISUAL_TASHKEEL_REMOVED"
    ).length,
    0
  );
});

const english = structuredClone(original);

english.language = "en";
english.voice = "en-US-GuyNeural";
english.videoTitle = "PID Control";
english.scenes[0].narration =
  "The controller reduces the error.";

const en = await run(english);

check("English narration unchanged", () => {
  assert.equal(
    en.data.scenes[0].narration,
    english.scenes[0].narration
  );
});

check("English production bypasses Arabic cleanup", () => {
  assert.equal(
    en.data.scenes[0].layers[0].text,
    english.scenes[0].layers[0].text
  );
});

console.log("");
console.log("TOTAL FUNCTIONAL TESTS: " + count);
console.log("ALL EDUCATIONAL WORKFLOW TESTS PASSED");
