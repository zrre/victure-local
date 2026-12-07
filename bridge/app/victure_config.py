"""Shared configuration for the Victure bridge and CLI."""

import json
import os
from pathlib import Path

from victure_payloads import (
    build_live_payload,
    build_heartbeat_payload,
)


def load_config():
    default = (
        Path(__file__).resolve().parent
        / "private"
        / "camera.json"
    )

    path = Path(os.environ.get("VICTURE_CONFIG", str(default)))
    config = json.loads(path.read_text())

    for key in ("uid", "uuid", "secret", "api_token"):
        if not isinstance(config.get(key), str) or not config[key]:
            raise ValueError(f"Missing configuration: {key}")

    config.setdefault(
        "live_payload", build_live_payload().hex()
    )

    config.setdefault(
        "heartbeat_payload", build_heartbeat_payload().hex()
    )

    for key, size in (
        ("live_payload", 16),
        ("heartbeat_payload", 104),
    ):
        if len(bytes.fromhex(config[key])) != size:
            raise ValueError(f"Invalid payload: {key}")

    require_audio = os.environ.get(
        "VICTURE_REQUIRE_AUDIO", "true"
    ).strip().lower()

    if require_audio not in ("true", "false"):
        raise ValueError(
            "VICTURE_REQUIRE_AUDIO must be true or false"
        )

    config["require_audio"] = require_audio == "true"

    return config


def api_bind():
    return os.environ.get("API_BIND", "127.0.0.1")


def api_port():
    port = int(os.environ.get("API_PORT", "8765"))

    if not 1 <= port <= 65535:
        raise ValueError("Invalid API port")

    return port


def api_url():
    host = api_bind()

    if host == "0.0.0.0":
        host = "127.0.0.1"
    elif ":" in host:
        host = "[::1]" if host == "::" else f"[{host}]"

    return os.environ.get(
        "VICTURE_API_URL",
        f"http://{host}:{api_port()}"
    ).rstrip("/")
