import json

from pathlib import Path
from job_processor import process_job

ROOT = Path(__file__).resolve().parents[1]

job = json.loads(
    (ROOT / "jobs" / "wing_test.json")
    .read_text(encoding="utf-8-sig")
)

job["productionId"] = "video-900005"

result = process_job(job)

print(
    "AUTOMATIC_ASSET_RESULT:",
    json.dumps(result, indent=2),
    flush=True,
)