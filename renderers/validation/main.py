
import json
import hashlib
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from jsonschema import Draft202012Validator, FormatChecker
from strict_json import strict_json_loads, StrictJSONError
from preflight import run_preflight

SCHEMA_PATH = Path("/contracts/production.schema.json")

MAX_INPUT_BYTES = 2_000_000

schema_bytes = SCHEMA_PATH.read_bytes()

schema = json.loads(schema_bytes.decode("utf-8-sig"))

Draft202012Validator.check_schema(schema)

schema_hash = hashlib.sha256(schema_bytes).hexdigest()

validator = Draft202012Validator(
    schema,
    format_checker=FormatChecker()
)

app = FastAPI(
    title="Production Validation Service",
    version="1.0.0"
)


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "video-validation-service",
        "version": "1.0.0",
        "schemaVersion": "2.0",
        "schemaDraft": "2020-12",
        "schemaSha256": schema_hash,
        "schemaLoaded": True,
        "schemaValidated": True
    }


@app.post("/validate")
async def validate_production(request: Request):

    body = bytearray()

    async for chunk in request.stream():
        body.extend(chunk)

        if len(body) > MAX_INPUT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Production JSON exceeds size limit."
            )

    try:
        payload = strict_json_loads(body)

    except StrictJSONError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="Production must be a JSON object."
        )

    errors = []

    for error in validator.iter_errors(payload):

        path = "$"

        for part in error.absolute_path:
            if isinstance(part, int):
                path += f"[{part}]"
            else:
                path += f".{part}"

        errors.append({
            "path": path,
            "message": error.message,
            "rule": error.validator
        })

    errors.sort(
        key=lambda item: (
            item["path"],
            item["message"]
        )
    )

    passed = len(errors) == 0

    return {
        "success": passed,
        "schemaVersion": "2.0",
        "schemaSha256": schema_hash,
        "validationStatus": (
            "PASSED" if passed else "FAILED"
        ),
        "totalErrors": len(errors),
        "errors": errors[:100],
        "errorsTruncated": len(errors) > 100,
        "readyForWorkflowValidation": passed,
        "readyForRendering": False
    }


@app.post("/preflight")
async def preflight_production(request: Request):

    body = bytearray()

    async for chunk in request.stream():

        body.extend(chunk)

        if len(body) > MAX_INPUT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Production JSON exceeds size limit."
            )

    try:
        payload = strict_json_loads(body)

    except StrictJSONError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="Production must be a JSON object."
        )

    errors = []

    for error in validator.iter_errors(payload):

        path = "$"

        for part in error.absolute_path:

            if isinstance(part, int):
                path += f"[{part}]"
            else:
                path += f".{part}"

        errors.append({
            "path": path,
            "message": error.message,
            "rule": error.validator
        })

    if errors:

        return {
            "success": False,
            "schemaVersion": "2.0",
            "schemaSha256": schema_hash,
            "validationStatus": "FAILED",
            "preflightStatus": "SKIPPED",
            "totalErrors": len(errors),
            "errors": errors[:100],
            "errorsTruncated": len(errors) > 100,
            "readyForWorkflowValidation": False,
            "readyForRendering": False
        }

    result = run_preflight(payload)

    result.update({
        "schemaVersion": "2.0",
        "schemaSha256": schema_hash,
        "validationStatus": "PASSED",
        "errorsTruncated": result["totalErrors"] > 100
    })

    return result
@app.post("/parse")
async def parse_production(request: Request):

    body = bytearray()

    async for chunk in request.stream():

        body.extend(chunk)

        if len(body) > MAX_INPUT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Production JSON exceeds size limit."
            )

    try:
        payload = strict_json_loads(body)

    except StrictJSONError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="Production must be a JSON object."
        )

    return {
        "success": True,
        "parseStatus": "PASSED",
        "parserVersion": "1.0.0",
        "production": payload,
        "readyForNormalization": True,
        "readyForRendering": False
    }
