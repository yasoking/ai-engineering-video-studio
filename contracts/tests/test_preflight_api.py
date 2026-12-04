
import copy
import json
import urllib.request
import urllib.error
from pathlib import Path

URL = "http://127.0.0.1:8008/preflight"

REFERENCE = Path(
    "/contracts/production.example.json"
)

REPORT = Path(
    "/tmp/preflight-regression-report.json"
)

reference = json.loads(
    REFERENCE.read_text(encoding="utf-8-sig")
)

results = []


def send(payload):

    if isinstance(payload, bytes):
        body = payload
    else:
        body = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False
        ).encode("utf-8")

    request = urllib.request.Request(
        URL,
        data=body,
        headers={
            "Content-Type": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            return (
                response.status,
                json.loads(response.read())
            )

    except urllib.error.HTTPError as error:

        return (
            error.code,
            json.loads(error.read())
        )


def run_test(
    name,
    payload,
    expected_success,
    expected_http=200,
    expected_preflight=None,
    expected_validation=None
):

    try:

        status, response = send(payload)

        checks = {
            "httpStatus": status == expected_http
        }

        if expected_http == 200:

            checks["success"] = (
                response.get("success")
                is expected_success
            )

            checks["renderingNotAuthorized"] = (
                response.get("readyForRendering")
                is False
            )

            checks["workflowAuthorization"] = (
                response.get(
                    "readyForWorkflowValidation"
                ) is expected_success
            )

            if expected_success:

                checks["zeroErrors"] = (
                    response.get("totalErrors") == 0
                )

                checks["postTTSRequired"] = (
                    response.get(
                        "requiresPostTTSValidation"
                    ) is True
                )

            else:

                checks["errorsReported"] = (
                    response.get("totalErrors", 0) > 0
                )

                checks["errorDetails"] = bool(
                    response.get("errors")
                )

        if expected_preflight is not None:

            checks["preflightStatus"] = (
                response.get("preflightStatus")
                == expected_preflight
            )

        if expected_validation is not None:

            checks["validationStatus"] = (
                response.get("validationStatus")
                == expected_validation
            )

        passed = all(checks.values())

        results.append({
            "name": name,
            "passed": passed,
            "checks": checks,
            "httpStatus": status,
            "response": response
        })

        print(
            f"{'PASS' if passed else 'FAIL'}: {name}",
            flush=True
        )

        if not passed:

            print(json.dumps({
                "checks": checks,
                "response": response
            }, indent=2))

    except Exception as error:

        results.append({
            "name": name,
            "passed": False,
            "exception": str(error)
        })

        print(f"FAIL: {name}: {error}")


def mutated(change):

    production = copy.deepcopy(reference)

    change(production)

    return production


def semantic_test(name, change):

    run_test(
        name,
        mutated(change),
        False,
        expected_preflight="FAILED",
        expected_validation="PASSED"
    )


print("=" * 65)
print("PREFLIGHT API REGRESSION TEST")
print("=" * 65)


# 1. Valid reference production

run_test(
    "Valid reference production",
    reference,
    True,
    expected_preflight="PASSED",
    expected_validation="PASSED"
)


# 2. Source integrity

semantic_test(
    "Unknown scientific reference",
    lambda p: p["scenes"][0].update({
        "sourceIds": ["REF999"]
    })
)


# 3. Layer timing

semantic_test(
    "Layer ends before it starts",
    lambda p: p["scenes"][0]["layers"][0].update({
        "startRatio": 0.8,
        "endRatio": 0.2
    })
)

semantic_test(
    "Zero-duration layer",
    lambda p: p["scenes"][0]["layers"][0].update({
        "startRatio": 0.5,
        "endRatio": 0.5
    })
)


# 4. Graph compatibility

semantic_test(
    "Reversed graph x-axis",
    lambda p: p["scenes"][2]["assets"][0]["graph"].update({
        "xRange": [20, -5, 5]
    })
)

semantic_test(
    "Reversed graph y-axis",
    lambda p: p["scenes"][2]["assets"][0]["graph"].update({
        "yRange": [2, -0.5, 0.5]
    })
)


# 5. Schema rejection before preflight

run_test(
    "Missing video title",
    mutated(lambda p: p.pop("videoTitle")),
    False,
    expected_preflight="SKIPPED",
    expected_validation="FAILED"
)

run_test(
    "Unsupported schema version",
    mutated(lambda p: p.update({
        "schemaVersion": "999"
    })),
    False,
    expected_preflight="SKIPPED",
    expected_validation="FAILED"
)

run_test(
    "Invalid FPS",
    mutated(lambda p: p["resolution"].update({
        "fps": 0
    })),
    False,
    expected_preflight="SKIPPED",
    expected_validation="FAILED"
)

run_test(
    "Empty scenes",
    mutated(lambda p: p.update({
        "scenes": []
    })),
    False,
    expected_preflight="SKIPPED",
    expected_validation="FAILED"
)


# 6. Strict JSON protection

run_test(
    "Reject duplicate JSON property",
    b'{"videoTitle":"A","videoTitle":"B"}',
    False,
    expected_http=400
)

run_test(
    "Reject malformed JSON",
    b'{"videoTitle":',
    False,
    expected_http=400
)

run_test(
    "Reject NaN",
    b'{"durationMinutes":NaN}',
    False,
    expected_http=400
)

run_test(
    "Reject numeric overflow",
    b'{"durationMinutes":1e999}',
    False,
    expected_http=400
)

run_test(
    "Reject non-object JSON",
    b'[]',
    False,
    expected_http=400
)

run_test(
    "Reject oversized request",
    b' ' * 2_000_001,
    False,
    expected_http=413
)


# 7. Recovery after rejected requests

run_test(
    "Valid production after invalid requests",
    reference,
    True,
    expected_preflight="PASSED",
    expected_validation="PASSED"
)


# Final report

passed = sum(
    result["passed"]
    for result in results
)

failed = len(results) - passed

report = {
    "totalTests": len(results),
    "passedTests": passed,
    "failedTests": failed,
    "success": failed == 0,
    "results": results
}

REPORT.write_text(
    json.dumps(
        report,
        indent=2,
        ensure_ascii=False
    ),
    encoding="utf-8"
)

print("=" * 65)
print("FINAL REGRESSION RESULTS")
print("=" * 65)
print("Total tests:", len(results))
print("Passed:", passed)
print("Failed:", failed)
print("Report:", REPORT)

raise SystemExit(0 if failed == 0 else 1)
