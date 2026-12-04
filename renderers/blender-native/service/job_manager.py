
import json
import queue
import threading
import uuid
import hashlib
import copy

from pathlib import Path
from datetime import datetime, timezone

from job_processor import (
    process_job,
    validate_job,
)


# ==========================================
# CONFIGURATION
# ==========================================

ROOT = Path(__file__).resolve().parent

JOBS_ROOT = ROOT / "state" / "managed_jobs"

JOBS_ROOT.mkdir(parents=True, exist_ok=True)

MAX_QUEUED_JOBS = 20

TERMINAL_STATES = {
    "COMPLETED",
    "FAILED",
    "CANCELLED",
}


def now():
    return datetime.now(
        timezone.utc
    ).isoformat()


class JobConflict(Exception):
    pass


class QueueFull(Exception):
    pass


# ==========================================
# JOB MANAGER
# ==========================================

class JobManager:

    def __init__(self):

        self.jobs = {}

        self.lock = threading.RLock()

        self.pending = queue.Queue(
            maxsize=MAX_QUEUED_JOBS
        )

        self.restore_jobs()

        self.worker = threading.Thread(
            target=self.worker_loop,
            daemon=True,
            name="BlenderJobWorker",
        )

        self.worker.start()

    # --------------------------------------
    # Persistent state
    # --------------------------------------

    def save(self, record):

        path = (
            JOBS_ROOT
            / f"{record['jobId']}.json"
        )

        temporary = path.with_suffix(".tmp")

        temporary.write_text(
            json.dumps(
                record,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        temporary.replace(path)

    def restore_jobs(self):

        for path in JOBS_ROOT.glob("*.json"):

            record = json.loads(
                path.read_text(encoding="utf-8")
            )

            if record["status"] not in TERMINAL_STATES:

                record["status"] = "FAILED"

                record["error"] = (
                    "Service restarted before "
                    "job completion"
                )

                record["updatedAt"] = now()
                record["finishedAt"] = now()

                self.save(record)

            self.jobs[record["jobId"]] = record

    # --------------------------------------
    # Job submission
    # --------------------------------------

    def submit(self, job):

        validate_job(job)

        serialized = json.dumps(
            job,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

        fingerprint = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        asset_key = (
            job["productionId"],
            job["sceneId"],
            job["assetId"],
        )

        with self.lock:

            for existing in self.jobs.values():

                if tuple(
                    existing["assetKey"]
                ) != asset_key:
                    continue

                if (
                    existing["fingerprint"]
                    == fingerprint
                ):
                    return copy.deepcopy(existing), True

                raise JobConflict(
                    "Asset identifier already "
                    "belongs to another request"
                )

            if self.pending.full():
                raise QueueFull("Job queue is full")

            job_id = uuid.uuid4().hex

            record = {
                "jobId": job_id,
                "assetKey": list(asset_key),
                "fingerprint": fingerprint,
                "status": "QUEUED",
                "createdAt": now(),
                "updatedAt": now(),
                "startedAt": None,
                "finishedAt": None,
                "request": copy.deepcopy(job),
                "result": None,
                "error": None,
            }

            self.save(record)

            self.jobs[job_id] = record

            self.pending.put_nowait(job_id)

            return copy.deepcopy(record), False

    # --------------------------------------
    # Status management
    # --------------------------------------

    def get(self, job_id):

        with self.lock:

            record = self.jobs.get(job_id)

            if record is None:
                return None

            return copy.deepcopy(record)

    def update(self, job_id, **changes):

        with self.lock:

            record = self.jobs[job_id]

            record.update(changes)

            record["updatedAt"] = now()

            self.save(record)

    def cancel(self, job_id):

        with self.lock:

            record = self.jobs.get(job_id)

            if record is None:
                return None

            if record["status"] == "CANCELLED":
                return copy.deepcopy(record)

            if record["status"] != "QUEUED":

                raise JobConflict(
                    "Only queued jobs can be "
                    "cancelled in this version"
                )

            self.update(
                job_id,
                status="CANCELLED",
                finishedAt=now(),
            )

            return copy.deepcopy(record)

    def stats(self):

        with self.lock:

            counts = {}

            for record in self.jobs.values():

                status = record["status"]

                counts[status] = (
                    counts.get(status, 0) + 1
                )

            active = sum(
                counts.get(status, 0)
                for status in (
                    "VALIDATING",
                    "RENDERING",
                    "ENCODING",
                    "VERIFYING",
                )
            )

            return {
                "workerReady": self.worker.is_alive(),
                "maxConcurrentJobs": 1,
                "maxQueuedJobs": MAX_QUEUED_JOBS,
                "queuedJobs": counts.get("QUEUED", 0),
                "activeJobs": active,
                "totalJobs": len(self.jobs),
                "statusCounts": counts,
            }

    # --------------------------------------
    # Single rendering worker
    # --------------------------------------

    def worker_loop(self):

        while True:

            job_id = self.pending.get()

            try:

                with self.lock:

                    record = self.jobs[job_id]

                    if record["status"] == "CANCELLED":
                        continue

                    self.update(
                        job_id,
                        status="VALIDATING",
                        startedAt=now(),
                    )

                    job = copy.deepcopy(
                        record["request"]
                    )

                def progress(status):

                    if status not in TERMINAL_STATES:

                        self.update(
                            job_id,
                            status=status,
                        )

                result = process_job(
                    job,
                    progress=progress,
                )

                result["processorJobId"] = result.pop(
                    "jobId"
                )

                result["jobId"] = job_id

                self.update(
                    job_id,
                    status="COMPLETED",
                    result=result,
                    finishedAt=now(),
                )

            except Exception as error:

                self.update(
                    job_id,
                    status="FAILED",
                    error=str(error),
                    finishedAt=now(),
                )

            finally:

                self.pending.task_done()
