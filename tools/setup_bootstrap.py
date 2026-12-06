#!/usr/bin/env python3

import argparse
import ipaddress
import json
import os
import struct
import subprocess
import sys

from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHOD = b"Getsrv"

sys.path.insert(0, str(ROOT / "bridge" / "app"))


def read_frames(packets):
    buffer = bytearray()
    end = None

    for sequence, payload in sorted(packets):
        if end is None:
            end = sequence

        if sequence > end:
            buffer.clear()
            end = sequence

        overlap = max(0, end - sequence)

        if overlap >= len(payload):
            continue

        buffer.extend(payload[overlap:])
        end = sequence + len(payload)

        while len(buffer) >= 4:
            length = struct.unpack(">I", buffer[:4])[0]

            if not 4 <= length <= 65536:
                buffer.clear()
                break

            if len(buffer) < length:
                break

            yield bytes(buffer[:length])
            del buffer[:length]


def extract_template(pcap, camera_ip):
    from victure_rpc import parse_protobuf
    from victure_crypto import decrypt_rpc

    display_filter = (
        f"tcp.port == 9000 && tcp.len > 0 "
        f"&& ip.addr == {camera_ip}"
    )

    result = subprocess.run(
        [
            "tshark", "-n", "-r", str(pcap),
            "-Y", display_filter,
            "-T", "fields",
            "-e", "tcp.stream",
            "-e", "ip.src",
            "-e", "tcp.seq",
            "-e", "tcp.payload",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    streams = defaultdict(list)

    for line in result.stdout.splitlines():
        parts = line.split("\t")

        if len(parts) != 4:
            continue

        stream, source, sequence, payload = parts

        if not payload or not sequence:
            continue

        streams[(stream, source)].append(
            (
                int(sequence),
                bytes.fromhex(payload.replace(":", ""))
            )
        )

    requests = {}
    responses = {}

    for (stream, source), packets in streams.items():
        for frame in read_frames(packets):
            try:
                outer = {
                    field: value
                    for field, wire, value
                    in parse_protobuf(frame[4:])
                }

                if outer.get(4) != METHOD:
                    continue

                if outer.get(8) != 1:
                    continue

                sequence = outer[5]

                plaintext = decrypt_rpc(
                    METHOD, sequence, outer[11]
                )

                key = (stream, sequence)

                if source == camera_ip:
                    inner = {
                        field: value
                        for field, wire, value
                        in parse_protobuf(plaintext)
                    }

                    camera_id = inner.get(5)

                    if (
                        isinstance(camera_id, bytes)
                        and len(camera_id) == 32
                    ):
                        requests[key] = camera_id

                elif outer.get(6) == 0:
                    responses[key] = frame

            except (ValueError, KeyError, TypeError,
                    IndexError, struct.error):
                continue

    for key, camera_id in requests.items():
        if key in responses:
            return {
                "version": 1,
                "camera_id_hex": camera_id.hex(),
                "response_frame_hex": responses[key].hex()
            }

    raise ValueError(
        "No matching Getsrv request and response found. "
        "Capture a complete camera boot exchange."
    )


def generate_certificate(directory, bootstrap_ip):
    cert = directory / "cert.pem"
    key = directory / "key.pem"

    if cert.exists() and key.exists():
        print("[OK] Existing TLS certificate retained")
        return

    if cert.exists() or key.exists():
        raise ValueError(
            "Incomplete existing TLS certificate/key pair"
        )

    subprocess.run(
        [
            "openssl", "req",
            "-x509",
            "-newkey", "rsa:2048",
            "-sha256",
            "-days", "3650",
            "-nodes",
            "-keyout", str(key),
            "-out", str(cert),
            "-subj", "/CN=victure-bootstrap.local",
            "-addext",
            (
                "subjectAltName="
                "DNS:victure-bootstrap.local,"
                f"IP:{bootstrap_ip}"
            )
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True
    )

    cert.chmod(0o600)
    key.chmod(0o600)

    print("[OK] TLS certificate generated")


def main():
    parser = argparse.ArgumentParser(
        description="Prepare local Victure bootstrap configuration"
    )

    parser.add_argument("--pcap", type=Path)
    parser.add_argument("--camera-ip", required=True)
    parser.add_argument("--bootstrap-ip", required=True)

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "private" / "bootstrap"
    )

    args = parser.parse_args()

    camera_ip = str(ipaddress.IPv4Address(args.camera_ip))
    bootstrap_ip = str(ipaddress.IPv4Address(args.bootstrap_ip))

    os.umask(0o077)

    directory = args.output_dir
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o700)

    template = directory / "getsrv-template.json"

    suffix = ROOT / "private" / "rpc-suffix.bin"

    if not suffix.is_file():
        parser.error(
            "Missing private/rpc-suffix.bin. "
            "Run extract_rpc_suffix.py first."
        )

    os.environ["VICTURE_RPC_SUFFIX_FILE"] = str(suffix)

    if template.exists():
        if args.pcap:
            parser.error(
                "Template already exists. "
                "Refusing to overwrite it."
            )

        print("[OK] Existing Getsrv template retained")

    else:
        if not args.pcap:
            parser.error(
                "--pcap is required when no template exists"
            )

        if not args.pcap.is_file():
            parser.error("PCAP file does not exist")

        data = extract_template(args.pcap, camera_ip)

        with template.open("x") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")

        template.chmod(0o600)

        print("[OK] Getsrv template generated")

    generate_certificate(directory, bootstrap_ip)

    print("[OK] Bootstrap configuration prepared")
    print("[INFO] Keep all generated files private")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(
            f"[ERROR] {type(exc).__name__}: setup failed",
            file=sys.stderr
        )
        sys.exit(1)
