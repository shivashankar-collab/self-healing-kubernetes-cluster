import os
import threading
import time
from http import HTTPStatus

from flask import Flask, jsonify, request


app = Flask(__name__)

START_TIME = time.time()
STARTUP_DELAY_SECONDS = int(os.getenv("STARTUP_DELAY_SECONDS", "15"))
LIVENESS_FAIL_FILE = os.getenv("LIVENESS_FAIL_FILE", "/tmp/fail-liveness")
READINESS_FAIL_FILE = os.getenv("READINESS_FAIL_FILE", "/tmp/fail-readiness")

state = {
    "ready": False,
    "active_load_generators": 0,
}
state_lock = threading.Lock()
readiness_thread_started = False


def initialize_readiness() -> None:
    time.sleep(STARTUP_DELAY_SECONDS)
    with state_lock:
        state["ready"] = True


def start_readiness_thread() -> None:
    global readiness_thread_started
    with state_lock:
        if readiness_thread_started:
            return
        readiness_thread_started = True
    threading.Thread(target=initialize_readiness, daemon=True).start()


def file_exists(path: str) -> bool:
    try:
        return os.path.exists(path)
    except OSError:
        return False


def burn_cpu(seconds: int) -> None:
    deadline = time.time() + seconds
    with state_lock:
        state["active_load_generators"] += 1
    try:
        while time.time() < deadline:
            _ = sum(i * i for i in range(10000))
    finally:
        with state_lock:
            state["active_load_generators"] -= 1


@app.get("/")
def index():
    uptime = round(time.time() - START_TIME, 1)
    with state_lock:
        ready = state["ready"]
        active_load = state["active_load_generators"]

    return jsonify(
        {
            "service": "video-search-reliability-demo",
            "uptime_seconds": uptime,
            "ready": ready,
            "active_load_generators": active_load,
            "startup_delay_seconds": STARTUP_DELAY_SECONDS,
            "liveness_fail_file": LIVENESS_FAIL_FILE,
            "readiness_fail_file": READINESS_FAIL_FILE,
        }
    )


@app.get("/health/live")
def liveness():
    if file_exists(LIVENESS_FAIL_FILE):
        return jsonify({"status": "failing-liveness"}), HTTPStatus.INTERNAL_SERVER_ERROR
    return jsonify({"status": "alive"})


@app.get("/health/ready")
def readiness():
    with state_lock:
        ready = state["ready"]

    if not ready or file_exists(READINESS_FAIL_FILE):
        return jsonify({"status": "not-ready"}), HTTPStatus.SERVICE_UNAVAILABLE
    return jsonify({"status": "ready"})


@app.post("/load")
def load():
    payload = request.get_json(silent=True) or {}
    seconds = int(payload.get("seconds", request.args.get("seconds", 30)))
    workers = int(payload.get("workers", request.args.get("workers", 1)))

    seconds = max(1, min(seconds, 300))
    workers = max(1, min(workers, 8))

    for _ in range(workers):
        worker = threading.Thread(target=burn_cpu, args=(seconds,), daemon=True)
        worker.start()

    return (
        jsonify(
            {
                "started_workers": workers,
                "duration_seconds": seconds,
                "message": "CPU load generation started",
            }
        ),
        HTTPStatus.ACCEPTED,
    )

start_readiness_thread()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
