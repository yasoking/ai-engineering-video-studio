
import fs from "node:fs";
import assert from "node:assert/strict";

const originalRaw = JSON.parse(
  fs.readFileSync("/tmp/workflow-original.json", "utf8")
);

const candidateRaw = JSON.parse(
  fs.readFileSync("/tmp/workflow-candidate.json", "utf8")
);

assert.ok(Array.isArray(originalRaw));
assert.ok(Array.isArray(candidateRaw));

assert.equal(originalRaw.length, 1);
assert.equal(candidateRaw.length, 1);

const original = originalRaw[0];
const candidate = candidateRaw[0];

const expectedChanges = [
  "Parse and Validate Production JSON",
  "Generate Scene Narration",
  "Build Remotion Composition",
  "Evaluate Preflight Result"
].sort();

assert.equal(original.id, candidate.id);
assert.equal(original.name, candidate.name);

assert.equal(original.nodes.length, 51);
assert.equal(candidate.nodes.length, 51);

console.log("WORKFLOW STRUCTURE: PASS");

assert.deepEqual(
  original.connections,
  candidate.connections
);

console.log("WORKFLOW CONNECTIONS: PASS");

assert.deepEqual(
  original.settings,
  candidate.settings
);

console.log("WORKFLOW SETTINGS: PASS");

const changed = [];

for (const node of original.nodes) {

  const matches = candidate.nodes.filter(
    n => n.id === node.id
  );

  assert.equal(matches.length, 1);

  const modified = matches[0];

  const {
    parameters: oldParameters,
    ...oldMetadata
  } = node;

  const {
    parameters: newParameters,
    ...newMetadata
  } = modified;

  assert.deepEqual(
    oldMetadata,
    newMetadata,
    `Node metadata changed: ${node.name}`
  );

  try {
    assert.deepEqual(oldParameters, newParameters);
  } catch {
    changed.push(node.name);
  }
}

assert.deepEqual(
  changed.sort(),
  expectedChanges
);

console.log("NODE METADATA AND CREDENTIALS: PASS");
console.log("EXPECTED MODIFICATIONS: PASS");

const AsyncFunction = Object.getPrototypeOf(
  async function () {}
).constructor;

let syntaxPassed = 0;

for (const node of candidate.nodes) {

  if (node.type !== "n8n-nodes-base.code") {
    continue;
  }

  const code = node.parameters.jsCode;

  assert.equal(typeof code, "string");

  try {

    new AsyncFunction(code);

    syntaxPassed++;

    console.log(`SYNTAX PASS: ${node.name}`);

  } catch (error) {

    throw new Error(
      `SYNTAX FAILED: ${node.name}: ${error.message}`
    );

  }
}

const narration = candidate.nodes.find(
  n => n.name === "Generate Scene Narration"
);

const expression = narration.parameters.jsonBody;

assert.ok(expression.includes("ar-SA-HamedNeural"));
assert.ok(expression.includes('"+0%"'));
assert.ok(expression.includes('"+0Hz"'));
assert.ok(!expression.includes('"+5%"'));
assert.ok(!expression.includes('"-10Hz"'));

console.log("NARRATION CONFIGURATION: PASS");

const preflight = candidate.nodes.find(
  n => n.name === "Evaluate Preflight Result"
);

assert.ok(
  preflight.parameters.jsCode.includes(
    "ce29242bf22242df853deaa3ce3139e4ebf59f79f15c64831992d8a42244a52d"
  )
);

console.log("CANONICAL SCHEMA HASH: PASS");

console.log("========================================");
console.log("TOTAL WORKFLOW NODES: 51");
console.log("MODIFIED NODES: 4");
console.log(`JAVASCRIPT NODES COMPILED: ${syntaxPassed}`);
console.log("ALL WORKFLOW INTEGRITY TESTS PASSED");
console.log("========================================");
