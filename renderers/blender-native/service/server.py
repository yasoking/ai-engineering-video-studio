
import os
import json
import secrets
import time
import re

from pathlib import Path
from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer,
)
from urllib.parse import urlparse

from job_manager import (
    JobManager,
    JobConflict,
    QueueFull,
)


# ==========================================
# CONFIGURATION
# ==========================================

SERVICE_ROOT = Path(__file__).resolve().parent

NATIVE_ROOT = SERVICE_ROOT.parent

API_KEY = (
    SERVICE_ROOT
    / "secrets"
    / "api_key.txt"
).read_text(encoding="ascii").strip()

if not re.fullmatch(r"[a-f0-9]{64}", API_KEY):
    raise RuntimeError("Invalid API key")

HOST = "127.0.0.1"
PORT = 8004

MAX_BODY_BYTES = 256 * 1024

START_TIME = time.monotonic()

BLENDER_PATH = Path(os.environ.get("BLENDER_EXECUTABLE") or (
    r"C:\Program Files\Blender Foundation"
    r"\Blender 4.5\blender.exe")
)

TEMPLATES = {
    "wing": {
        "file": NATIVE_ROOT
        / "templates"
        / "wing_production.py",

        "animations": [
            "static",
            "orbit",
            "exploded",
            "assembly",
        ],

        "qualityProfiles": [
            "draft",
            "standard",
            "professional",
            "premium",
        ],

        "supportsTransparency": True,
    }
}

TEMPLATES["universal"] = ({
        "file": NATIVE_ROOT
        / "templates"
        / "universal_production.py",

        "animations": [
            "static",
            "orbit",
            "exploded",
            "assembly",
        ],

        "qualityProfiles": [
            "draft",
            "standard",
            "professional",
            "premium",
        ],

        "supportsTransparency": True,
    })

manager = None


# ==========================================
# HTTP HANDLER
# ==========================================

class APIHandler(BaseHTTPRequestHandler):

    server_version = "BlenderNativeAPI/1.1"
    sys_version = ""

    def setup(self):

        super().setup()

        self.connection.settimeout(15)

    def send_json(self, status, data):

        payload = json.dumps(
            data,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

        self.send_response(status)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8",
        )

        self.send_header(
            "Content-Length",
            str(len(payload)),
        )

        self.send_header(
            "Cache-Control",
            "no-store",
        )

        self.end_headers()

        self.wfile.write(payload)

    def authenticate(self):

        supplied = self.headers.get(
            "Authorization", ""
        )

        expected = f"Bearer {API_KEY}"

        if secrets.compare_digest(
            supplied.encode("utf-8"),
            expected.encode("utf-8"),
        ):
            return True

        self.send_json(401, {
            "success": False,
            "error": "UNAUTHORIZED",
        })

        return False

    def read_json(self):

        if self.headers.get("Transfer-Encoding"):
            raise ValueError(
                "Transfer-Encoding is not supported"
            )

        if (
            self.headers.get_content_type()
            != "application/json"
        ):
            raise ValueError(
                "Content-Type must be application/json"
            )

        length = int(
            self.headers.get("Content-Length", "0")
        )

        if not 0 < length <= MAX_BODY_BYTES:
            raise ValueError("Invalid request size")

        raw = self.rfile.read(length)

        if len(raw) != length:
            raise ValueError("Incomplete request body")

        def reject_constant(value):
            raise ValueError(
                f"Invalid JSON constant: {value}"
            )

        return json.loads(
            raw.decode("utf-8-sig"),
            parse_constant=reject_constant,
        )

    def public_job(self, record):

        return {
            "jobId": record["jobId"],
            "status": record["status"],
            "createdAt": record["createdAt"],
            "updatedAt": record["updatedAt"],
            "startedAt": record["startedAt"],
            "finishedAt": record["finishedAt"],
            "result": record["result"],
            "error": record["error"],
        }

    # --------------------------------------
    # GET endpoints
    # --------------------------------------

    def do_GET(self):

        if not self.authenticate():
            return

        route = urlparse(self.path).path

        if route == "/health":

            blender_ready = BLENDER_PATH.is_file()

            templates_ready = all(
                item["file"].is_file()
                for item in TEMPLATES.values()
            )

            stats = manager.stats()

            healthy = (
                blender_ready
                and templates_ready
                and stats["workerReady"]
            )

            self.send_json(
                200 if healthy else 503,
                {
                    "status": (
                        "healthy"
                        if healthy
                        else "unhealthy"
                    ),
                    "service": "video-blender-native",
                    "version": "1.1.0",
                    "engine": "blender",
                    "renderer": "eevee",
                    "platform": "windows",
                    "blenderAvailable": blender_ready,
                    "templatesReady": templates_ready,
                    "authentication": True,
                    "jobProcessorReady": stats[
                        "workerReady"
                    ],
                    "uptimeSeconds": round(
                        time.monotonic() - START_TIME,
                        2,
                    ),
                    "queue": stats,
                },
            )

            return

        if route == "/templates":

            templates = []

            for name, config in TEMPLATES.items():

                templates.append({
                    "name": name,
                    "available": config[
                        "file"
                    ].is_file(),
                    "animations": config[
                        "animations"
                    ],
                    "qualityProfiles": config[
                        "qualityProfiles"
                    ],
                    "supportsTransparency": config[
                        "supportsTransparency"
                    ],
                })

            self.send_json(200, {
                "success": True,
                "templates": templates,
            })

            return

        match = re.fullmatch(
            r"/jobs/([a-f0-9]{32})",
            route,
        )

        if match:

            record = manager.get(match.group(1))

            if record is None:

                self.send_json(404, {
                    "success": False,
                    "error": "JOB_NOT_FOUND",
                })

            else:

                self.send_json(
                    200,
                    self.public_job(record),
                )

            return

        self.send_json(404, {
            "success": False,
            "error": "NOT_FOUND",
        })

    # --------------------------------------
    # POST endpoints
    # --------------------------------------

    def do_POST(self):

        if not self.authenticate():
            return

        route = urlparse(self.path).path

        try:

            if route == "/jobs":

                job = self.read_json()

                record, duplicate = manager.submit(job)

                response = self.public_job(record)

                response["success"] = True

                response["duplicate"] = duplicate

                response["statusUrl"] = (
                    f"/jobs/{record['jobId']}"
                )

                self.send_json(
                    200 if duplicate else 202,
                    response,
                )

                return

            match = re.fullmatch(
                r"/jobs/([a-f0-9]{32})/cancel",
                route,
            )

            if match:

                record = manager.cancel(
                    match.group(1)
                )

                if record is None:

                    self.send_json(404, {
                        "success": False,
                        "error": "JOB_NOT_FOUND",
                    })

                else:

                    self.send_json(
                        200,
                        self.public_job(record),
                    )

                return

            self.send_json(404, {
                "success": False,
                "error": "NOT_FOUND",
            })

        except ValueError as error:

            self.send_json(400, {
                "success": False,
                "error": str(error),
            })

        except JobConflict as error:

            self.send_json(409, {
                "success": False,
                "error": str(error),
            })

        except QueueFull as error:

            self.send_json(429, {
                "success": False,
                "error": str(error),
            })

        except Exception as error:

            print(
                "API_ERROR:",
                repr(error),
                flush=True,
            )

            self.send_json(500, {
                "success": False,
                "error": "INTERNAL_SERVER_ERROR",
            })


# ==========================================
# START SERVICE
# ==========================================

if __name__ == "__main__":

    server = ThreadingHTTPServer(
        (HOST, PORT),
        APIHandler,
    )

    try:

        manager = JobManager()

        print(
            f"Blender Native API listening on "
            f"http://{HOST}:{PORT}",
            flush=True,
        )

        print(
            "Authentication enabled",
            flush=True,
        )

        print(
            "Asynchronous job processor ready",
            flush=True,
        )

        server.serve_forever()

    except KeyboardInterrupt:

        print(
            "Stopping service",
            flush=True,
        )

    finally:

        server.server_close()
