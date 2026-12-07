#!/usr/bin/env python3

import json
import logging
import os
import subprocess
import time
import urllib.request
from pathlib import Path

CONTAINER = os.environ["CONTAINER"]
HA_URL = os.environ["HA_URL"].rstrip("/")
WEBHOOK_ID = os.environ["WEBHOOK_ID"]

FAILURE_THRESHOLD = 180
SOFT_RECOVERY_WAIT = 90
CAMERA_BOOT_WAIT = 90
RECOVERY_COOLDOWN = 900
MAX_HARD_RECOVERIES = 3

STATE = Path("/var/lib/victure-recovery/state.json")

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(message)s"
)

log = logging.getLogger("victure-recovery")


def docker(*args, timeout=30):
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True
    ).stdout.strip()


def running():
    return docker(
        "inspect",
        "--format", "{{.State.Running}}",
        CONTAINER
    ) == "true"


def probe_status():
    try:
        output = docker(
            "exec", CONTAINER,
            "python", "victure_cli.py", "health",
            timeout=10
        )

        data = json.loads(output)

        if isinstance(data, dict):
            if data.get("status") == "healthy":
                return "healthy"

    except subprocess.CalledProcessError as exc:
        # The CLI exits with code 1 for HTTP 503.
        # Only accept an explicit camera status from the API.
        header, _, body = (exc.stdout or "").partition("\n")

        if exc.returncode == 1 and header.strip() == "HTTP 503":
            try:
                data = json.loads(body)

                if isinstance(data, dict):
                    status = data.get("status")

                    if status in ("offline", "degraded"):
                        return status

            except (ValueError, TypeError):
                pass

    except (subprocess.SubprocessError, OSError, ValueError, TypeError):
        pass

    return "unknown"


def healthy():
    return probe_status() == "healthy"


def wait_healthy(seconds):
    deadline = time.monotonic() + seconds

    while time.monotonic() < deadline:
        if healthy():
            return True

        time.sleep(5)

    return False


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())

    return {
        "bad_since": 0,
        "next_attempt": 0,
        "hard_recoveries": [],
        "pending_start": False
    }


def save_state(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(STATE)


def power_cycle():
    request = urllib.request.Request(
        f"{HA_URL}/api/webhook/{WEBHOOK_ID}",
        data=b"",
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        log.info(
            "HA webhook HTTP status: %s",
            response.status
        )


def mark_healthy(state):
    state["bad_since"] = 0
    save_state(state)


def main():
    state = load_state()
    now = time.time()

    # Recover bridge after an interrupted hard recovery.
    if state.get("pending_start"):
        log.warning("Completing interrupted recovery")
        docker("start", CONTAINER)
        state["pending_start"] = False
        state["bad_since"] = 0
        save_state(state)
        return

    # Respect manual container shutdown.
    if not running():
        mark_healthy(state)
        return

    status = probe_status()

    if status == "unknown":
        log.warning("Camera status unknown; recovery skipped")
        mark_healthy(state)
        return

    if status == "healthy":
        if state["bad_since"]:
            log.info("Camera healthy again")
            mark_healthy(state)
        return

    if not state["bad_since"]:
        state["bad_since"] = now
        save_state(state)
        log.warning("Camera unhealthy; monitoring")
        return

    if now - state["bad_since"] < FAILURE_THRESHOLD:
        return

    if now < state["next_attempt"]:
        return

    state["next_attempt"] = now + RECOVERY_COOLDOWN
    save_state(state)

    # Soft recovery.
    log.warning("Starting soft recovery")

    try:
        docker("restart", "--time", "15", CONTAINER,
               timeout=45)

        if wait_healthy(SOFT_RECOVERY_WAIT):
            log.info("Soft recovery successful")
            mark_healthy(state)
            return

    except Exception as exc:
        log.warning(
            "Soft recovery error: %s",
            type(exc).__name__
        )
        return

    # Reconfirm camera failure before cutting its power.
    if not running():
        mark_healthy(state)
        return

    status = probe_status()

    if status == "healthy":
        mark_healthy(state)
        return

    if status not in ("offline", "degraded"):
        log.warning("Camera status unknown; hard recovery skipped")
        mark_healthy(state)
        return

    # Persistent hard recovery rate limit.
    now = time.time()

    history = [
        t for t in state["hard_recoveries"]
        if now - t < 3600
    ]

    if len(history) >= MAX_HARD_RECOVERIES:
        log.error("Hourly hard recovery limit reached")
        return

    if history and now - history[-1] < RECOVERY_COOLDOWN:
        log.warning("Hard recovery cooldown active")
        return

    log.warning("Starting hard recovery")

    state["pending_start"] = True
    save_state(state)

    try:
        docker("stop", "--time", "15", CONTAINER,
               timeout=45)

        history.append(time.time())
        state["hard_recoveries"] = history
        save_state(state)

        try:
            power_cycle()

        except Exception as exc:
            log.error(
                "HA webhook error: %s",
                type(exc).__name__
            )

        log.info("Waiting for camera initialization")
        time.sleep(CAMERA_BOOT_WAIT)

    finally:
        docker("start", CONTAINER)

        state["pending_start"] = False
        state["next_attempt"] = time.time() + RECOVERY_COOLDOWN
        save_state(state)

    if wait_healthy(90):
        log.info("Hard recovery successful")
        mark_healthy(state)
    else:
        log.error("Hard recovery unsuccessful")


if __name__ == "__main__":
    main()
