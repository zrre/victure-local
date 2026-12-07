from queue import Full
from victure_control_v4 import (
    control_api,
    persistent_control_api,
)
from victure_rtsp import rtsp_output
import socket
import struct
import time

from collections import Counter
from itertools import count

from victure_transport_local import open_local
from victure_protocol import VictureProtocol, PROTOCOL_MAGIC
from victure_config import load_config
from victure_crypto import load_rpc_suffix


def control_packet(command, sequence, payload=b""):
    return (
        struct.pack(">I", 20 + len(payload))
        + PROTOCOL_MAGIC
        + b"\x50\x00"
        + struct.pack("<H", command)
        + struct.pack(">I", sequence)
        + payload
    )


def receive_frames(sock, parser, seconds, heartbeat=None):
    deadline = time.monotonic() + seconds
    sock.settimeout(0.1)

    while time.monotonic() < deadline:
        if heartbeat:
            heartbeat()
        try:
            data = sock.recv(65536)
        except socket.timeout:
            continue

        if not data:
            raise ConnectionError("Connection closed")

        yield from parser.feed(data)


def main(config, api=None):
    uid = config["uid"].encode()
    uuid = config["uuid"].encode()
    secret = config["secret"].encode()

    if not all((uid, uuid, secret)):
        raise ValueError("Missing credentials")

    live_parameters = bytes.fromhex(config["live_payload"])
    # This payload intentionally contains an inner control
    # header and must remain wrapped by control_packet().
    heartbeat_payload = bytes.fromhex(config["heartbeat_payload"])

    with open_local(config) as sock:

        parser = VictureProtocol()

        # Capability probe
        sock.sendall(
            control_packet(0x99, 1, b"\xa5")
        )

        print("Capability probe sent")

        capability_ok = False

        for frame in receive_frames(sock, parser, 10):
            if frame.get("command") == "0x99":
                print(
                    "Capability response:",
                    frame["size"], "bytes"
                )
                capability_ok = True
                break

        if not capability_ok:
            print("No capability response")
            return

        sequence = count(2)
        next_heartbeat = 0

        def heartbeat():
            nonlocal next_heartbeat

            now = time.monotonic()

            if now >= next_heartbeat:
                seq = next(sequence)

                sock.sendall(
                    control_packet(
                        0x0e, seq, heartbeat_payload
                    )
                )

                print(f"Heartbeat sent: seq={seq}")
                next_heartbeat = now + 5

        heartbeat()

        # Start live video and audio
        sock.sendall(
            control_packet(0x3e, next(sequence), live_parameters)
        )

        print("StartLiveAV sent")

        counts = Counter()

        session_context = (
            api.session(sock, control_packet, sequence)
            if api is not None
            else control_api(
                sock, control_packet, sequence, config
            )
        )

        try:
            with rtsp_output() as (video, audio), session_context as controls:


                def tick():
                    controls.check_video_timeout()

                    controls.tick()
                    heartbeat()


                for frame in receive_frames(sock, parser, float("inf"), tick):
                    controls.observe(frame)

                    if frame["type"] == "control":
                        print(
                            "Control response:",
                            frame["command"],
                            frame["size"]
                        )

                    elif frame["type"] == "media":
                        codec = frame["codec"]
                        counts[codec] += 1

                        if codec == "H265":
                            video.write(frame["payload"])

                        elif codec == "G711_ALAW":
                            audio.write(frame["payload"])

                        if sum(counts.values()) == 1:
                            print("FIRST LIVE MEDIA PACKET!")

        except ConnectionError as exc:
            print("Stream disconnected:", exc)

        finally:
            try:
                sock.sendall(control_packet(0x11, next(sequence)))
                print("StopLiveVideo sent")
            except OSError:
                pass

        print("Received media:", dict(counts))


def run_forever():
    config = load_config()
    load_rpc_suffix()
    delay = 2

    print("Victure Local v0.2.1 starting")
    print("Automatic reconnect enabled")
    print("Video watchdog enabled: 20 seconds")

    with persistent_control_api(config) as api:
        while True:
            started = time.monotonic()

            try:
                main(config, api)

            except (OSError, RuntimeError, ValueError, Full) as exc:
                print(f"Session failed: {exc!r}")

            if time.monotonic() - started >= 60:
                delay = 2

            print(f"Reconnecting in {delay} seconds")
            time.sleep(delay)
            delay = min(delay * 2, 60)


if __name__ == "__main__":
    try:
        run_forever()
    except KeyboardInterrupt:
        print("\nVicture service stopped")

