#!/usr/bin/env python3

"""Prepare local Victure camera configuration."""

import argparse
import ipaddress
import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private"
CREDENTIALS = PRIVATE / "credentials"


def main():
    parser = argparse.ArgumentParser(
        description="Configure a Victure camera."
    )

    parser.add_argument("--credentials", type=Path)
    parser.add_argument("--camera-ip")

    args = parser.parse_args()

    files = sorted(CREDENTIALS.glob("*.json"))

    if args.credentials:
        source = args.credentials
    elif len(files) == 1:
        source = files[0]
    elif not files:
        parser.error("No extracted camera credentials found")
    else:
        print("Available cameras:")

        for index, path in enumerate(files, 1):
            data = json.loads(path.read_text())
            print(
                f"  {index}. {data.get('name')} "
                f"({data.get('model')}) "
                f"- {data.get('camera_ip')}"
            )

        try:
            index = int(input("Select camera: ")) - 1
            if not 0 <= index < len(files):
                raise ValueError
            source = files[index]
        except ValueError:
            parser.error("Invalid camera selection")

    data = json.loads(source.read_text())

    for key in ("uid", "uuid", "secret"):
        if not isinstance(data.get(key), str) or not data[key]:
            parser.error(f"Missing credential: {key}")

    suffix = PRIVATE / "rpc-suffix.bin"

    if not suffix.is_file():
        parser.error("RPC suffix missing. Run extract_rpc_suffix.py")

    if len(suffix.read_bytes()) != 12:
        parser.error("Invalid RPC suffix length")

    try:
        camera_ip = str(ipaddress.IPv4Address(
            args.camera_ip or data.get("camera_ip")
        ))
    except (ValueError, TypeError):
        parser.error("Invalid camera IP. Use --camera-ip")

    config = {
        "uid": data["uid"],
        "uuid": data["uuid"],
        "secret": data["secret"],
        "api_token": secrets.token_hex(32),
        "name": data.get("name"),
        "model": data.get("model"),
        "firmware": data.get("firmware"),
        "mac": data.get("mac"),
        "camera_ip": camera_ip,
    }

    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    target = PRIVATE / "camera.json"

    try:
        fd = os.open(
            target,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )

        with os.fdopen(fd, "w") as output:
            json.dump(config, output, indent=2)
            output.write("\n")

    except FileExistsError:
        parser.error("Camera configuration already exists")

    print("\nVicture Local - Setup complete")
    print(f"Camera: {config['name']}")
    print(f"Model: {config['model']}")
    print(f"Firmware: {config['firmware']}")
    print(f"Camera IP: {camera_ip}")
    print("RPC suffix: OK")
    print("API token: Generated")
    print(f"Configuration: {target}")


if __name__ == "__main__":
    main()
