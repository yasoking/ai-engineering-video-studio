
import copy
import json
import hashlib
import sys
import urllib.request
import urllib.error
from pathlib import Path

BASE_URL = "http://127.0.0.1:8008"

CONTRACTS = Path("/contracts")

reference = json.loads(
    (CONTRACTS / "production.example.json")
    .read_text(encoding="utf-8-sig")
)

schema_hash = hashlib.sha256(
    (CONTRACTS / "production.schema.json").read_bytes()
).hexdigest()

results = []


def request(body):
    req = urllib.request.Request(
        BASE_URL + "/validate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())

    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def run_test(name, payload, expected_valid,
             expected_http=200, raw=False):

    try:
        body = (
            payload if raw else
            json.dumps(
                payload,
                ensure_ascii=False
            ).encode("utf-8")
        )

        status, response = request(body)

        checks = {
            "httpStatus": status == expected_http
        }

        if expected_http == 200:

            checks.update({
                "success":
                    response.get("success") is expected_valid,

                "validationStatus":
                    response.get("validationStatus") ==
                    ("PASSED" if expected_valid else "FAILED"),

                "schemaVersion":
                    response.get("schemaVersion") == "2.0",

                "schemaHash":
                    response.get("schemaSha256") == schema_hash,

                "errorCount":
                    response.get("totalErrors", -1) == 0
                    if expected_valid else
                    response.get("totalErrors", 0) > 0,

                "workflowReadiness":
                    response.get(
                        "readyForWorkflowValidation"
                    ) is expected_valid,

                "renderingBlocked":
                    response.get("readyForRendering") is False,

                "errorList":
                    isinstance(response.get("errors"), list)
            })

        else:
            checks["errorDetail"] = "detail" in response

        passed = all(checks.values())

        result = {
            "name": name,
            "passed": passed,
            "checks": checks,
            "httpStatus": status
        }

        if not passed:
            result["response"] = response

    except Exception as error:

        passed = False

        result = {
            "name": name,
            "passed": False,
            "exception": str(error)
        }

    results.append(result)

    print(
        f"{'PASS' if passed else 'FAIL'}: {name}",
        flush=True
    )

    if not passed:
        print(json.dumps(result, indent=2))


def mutation(name, path, value=None, remove=False):

    payload = copy.deepcopy(reference)

    target = payload

    for key in path[:-1]:
        target = target[key]

    if remove:
        del target[path[-1]]
    else:
        target[path[-1]] = value

    run_test(name, payload, False)


print("=" * 65)
print("PRODUCTION VALIDATION API REGRESSION TEST")
print("=" * 65)

# -------------------------------------------------
# Discover reference asset locations
# -------------------------------------------------

locations = {}

for si, scene in enumerate(reference["scenes"]):
    for ai, asset in enumerate(scene["assets"]):

        locations[asset["template"]] = [
            "scenes", si, "assets", ai
        ]

wing = locations["wing"]
equation = locations["equation"]
graph = locations["graph"]

# -------------------------------------------------
# 1. Valid reference production
# -------------------------------------------------

run_test("Valid reference production", reference, True)

# -------------------------------------------------
# 2. Required properties
# -------------------------------------------------

for key in [
    "schemaVersion",
    "videoTitle",
    "language",
    "voice",
    "durationMinutes",
    "quality",
    "resolution",
    "sources",
    "scenes"
]:
    mutation(
        f"Missing required root property: {key}",
        [key],
        remove=True
    )

mutation(
    "Missing scene sourceIds",
    ["scenes", 0, "sourceIds"],
    remove=True
)

# -------------------------------------------------
# 3. Unknown properties
# -------------------------------------------------

mutation("Unknown root property", ["unexpected"], True)

mutation(
    "Unexpected runtime productionId",
    ["productionId"],
    "video-999999"
)

mutation(
    "Unexpected normalizationReport",
    ["normalizationReport"],
    {}
)

mutation(
    "Unknown geometry property",
    wing + ["geometry", "unexpected"],
    123
)

mutation(
    "Legacy sweep alias",
    wing + ["geometry", "sweep"],
    10
)

# -------------------------------------------------
# 4. Production metadata
# -------------------------------------------------

mutation("Unsupported schema version",
         ["schemaVersion"], "99.0")

mutation("Unsupported language",
         ["language"], "xx")

mutation("Voice language mismatch",
         ["voice"], "ar-SA-HamedNeural")

mutation("Unsupported quality",
         ["quality"], "unknown")

mutation("Negative duration",
         ["durationMinutes"], -1)

mutation("Zero FPS",
         ["resolution", "fps"], 0)

mutation("Unsupported resolution width",
         ["resolution", "width"], 123)

# -------------------------------------------------
# 5. Blender geometry
# -------------------------------------------------

for key, value in [
    ("span", 0.1),
    ("span", 21),
    ("rootChord", 0.01),
    ("tipChord", 6),
    ("sweepDegrees", 90),
    ("dihedralDegrees", 45),
    ("twistDegrees", -30),
    ("ribCount", 100)
]:
    mutation(
        f"Invalid Blender geometry: {key}={value}",
        wing + ["geometry", key],
        value
    )

# -------------------------------------------------
# 6. Manim equations
# -------------------------------------------------

mutation(
    "Empty equation list",
    equation + ["equations"],
    []
)

mutation(
    "Invalid equation font size",
    equation + ["equations", 0, "fontSize"],
    1000
)

mutation(
    "Unsupported equation transition",
    equation + ["equations", 0, "transition"],
    "unknown"
)

mutation(
    "Unsupported equation color",
    equation + ["equations", 0, "color"],
    "not-a-color"
)

mutation(
    "Negative equation animation duration",
    equation + ["animation", "durationSeconds"],
    -5
)

mutation(
    "Excessive equation animation duration",
    equation + ["animation", "durationSeconds"],
    61
)

# -------------------------------------------------
# 7. Manim graphs
# -------------------------------------------------

mutation(
    "Empty graph curves",
    graph + ["graph", "curves"],
    []
)

mutation(
    "Insufficient curve points",
    graph + ["graph", "curves", 0, "points"],
    [[0, 0]]
)

mutation(
    "Invalid curve stroke width",
    graph + ["graph", "curves", 0, "strokeWidth"],
    100
)

mutation(
    "Invalid graph xRange type",
    graph + ["graph", "xRange"],
    "invalid"
)

mutation(
    "Invalid graph yRange type",
    graph + ["graph", "yRange"],
    None
)

mutation(
    "Excessive graph animation duration",
    graph + ["animation", "durationSeconds"],
    61
)

# -------------------------------------------------
# 8. Remotion layers
# -------------------------------------------------

layer = ["scenes", 0, "layers", 0]

mutation("Unsupported layer type",
         layer + ["type"], "unknown")

mutation("Invalid layer opacity",
         layer + ["opacity"], 2)

mutation("Negative layer start ratio",
         layer + ["startRatio"], -0.5)

mutation("Invalid layer end ratio",
         layer + ["endRatio"], 2)

mutation("Missing layer identifier",
         layer + ["id"], remove=True)

mutation("Unknown layer property",
         layer + ["unexpected"], True)

# -------------------------------------------------
# 9. Malformed requests and recovery
# -------------------------------------------------

run_test(
    "Malformed JSON",
    b'{"scenes":',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Non-object JSON",
    [],
    False,
    expected_http=400
)

run_test(
    "Oversized request",
    b' ' * 2_000_001,
    False,
    expected_http=413,
    raw=True
)

run_test(
    "Valid production after invalid requests",
    reference,
    True
)

# -------------------------------------------------
# 10. Strict JSON parser regression tests
# -------------------------------------------------

run_test(
    "Reject duplicate root property",
    b'{"videoTitle":"First","videoTitle":"Second"}',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Reject duplicate nested property",
    b'{"geometry":{"span":2,"span":5}}',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Reject NaN",
    b'{"durationMinutes":NaN}',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Reject positive Infinity",
    b'{"durationMinutes":Infinity}',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Reject negative Infinity",
    b'{"durationMinutes":-Infinity}',
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Reject numeric overflow",
    b'{"durationMinutes":1e999}',
    False,
    expected_http=400,
    raw=True
)

deep_json = (
    b'{"nested":'
    + b'[' * 100
    + b'0'
    + b']' * 100
    + b'}'
)

run_test(
    "Reject excessive JSON nesting",
    deep_json,
    False,
    expected_http=400,
    raw=True
)

run_test(
    "Valid production after strict parser rejections",
    reference,
    True
)

# -------------------------------------------------
# Final report
# -------------------------------------------------

passed_count = sum(r["passed"] for r in results)
failed_count = len(results) - passed_count

report = {
    "suite": "production-validation-api",
    "schemaSha256": schema_hash,
    "totalTests": len(results),
    "passedTests": passed_count,
    "failedTests": failed_count,
    "success": failed_count == 0,
    "results": results
}

report_path = Path("/tmp/validation-regression-report.json")

report_path.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)

print("=" * 65)
print("FINAL REGRESSION RESULTS")
print("=" * 65)
print("Total tests:", len(results))
print("Passed:", passed_count)
print("Failed:", failed_count)
print("Report:", report_path)

sys.exit(0 if failed_count == 0 else 1)
