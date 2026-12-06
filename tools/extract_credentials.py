"""Extract configuration for the user's own Victure cameras."""

import json
import os
import re
import socket
import struct
from pathlib import Path
from urllib.parse import urlsplit

from mitmproxy import ctx


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "private" / "credentials"


def decode_ip(value):
    if not isinstance(value, int):
        return None

    if not 0 < value <= 0xFFFFFFFF:
        return None

    return socket.inet_ntoa(struct.pack("<I", value))


class CredentialExtractor:

    def response(self, flow):
        host = flow.request.pretty_host.lower()

        if not (
            host == "govicture.com"
            or host.endswith(".govicture.com")
        ):
            return

        path = urlsplit(flow.request.url).path

        if path != "/v2/device/list":
            return

        if flow.response.status_code != 200:
            return

        try:
            response = json.loads(flow.response.get_text())
        except (ValueError, TypeError):
            return

        if response.get("code") != 1000:
            return

        uid = flow.request.headers.get("uid", "").strip()

        if not uid:
            ctx.log.warn("Account UID header missing")
            return

        data = response.get("data")

        if not isinstance(data, dict):
            return

        devices = data.get("data", [])

        if not isinstance(devices, list):
            return

        ctx.log.info(f"Camera list received: {len(devices)} devices")

        for device in devices:
            if isinstance(device, dict):
                self.save_camera(uid, device)

    def save_camera(self, uid, device):
        uuid = device.get("uuid")
        secret = device.get("secret")

        if not isinstance(uuid, str):
            return

        if not re.fullmatch(r"[0-9a-fA-F]{32}", uuid):
            ctx.log.warn("Invalid camera UUID")
            return

        if not isinstance(secret, str) or not secret:
            ctx.log.warn("Camera secret missing")
            return

        credentials = {
            "uid": uid,
            "uuid": uuid,
            "secret": secret,
            "name": device.get("name"),
            "model": device.get("type"),
            "firmware": device.get("version"),
            "mac": device.get("mac"),
            "camera_ip": decode_ip(device.get("local_ip")),
        }

        OUTPUT.mkdir(mode=0o700, parents=True, exist_ok=True)

        target = OUTPUT / f"{uuid}.json"

        try:
            fd = os.open(
                target,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )

            with os.fdopen(fd, "w") as file:
                json.dump(credentials, file, indent=2)
                file.write("\n")

        except FileExistsError:
            ctx.log.info("Credentials file already exists")
            return

        ctx.log.info("Camera credentials extracted successfully")
        ctx.log.info(f"Camera: {credentials['name']}")
        ctx.log.info(f"Model: {credentials['model']}")
        ctx.log.info(f"Firmware: {credentials['firmware']}")
        ctx.log.info(f"Local IP: {credentials['camera_ip']}")


addons = [CredentialExtractor()]
