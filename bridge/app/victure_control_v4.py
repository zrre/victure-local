from victure_config import api_bind, api_port
import hmac
import json
import time
import threading

from queue import Queue, Empty, Full
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager


DIRECTIONS = {
    "up":    0x67,
    "down":  0x65,
    "left":  0x69,
    "right": 0x6B,
    "stop":  0x64,
}

IR_MODES = {
    "night": 0x00,
    "day":   0x01,
    "auto":  0x02,
}


class CameraControl:

    def __init__(self, send, require_audio=True):
        self.require_audio = require_audio
        self.send = send
        self.queue = Queue(maxsize=4)
        self.stop_at = None
        self.started = time.monotonic()
        self.stats_lock = threading.Lock()

        self.stats = {
            "video": {"packets": 0, "last": None},
            "audio": {"packets": 0, "last": None},
            "heartbeat": {"packets": 0, "last": None},
        }

    def observe(self, frame):
        key = None

        if frame["type"] == "media":
            if frame["codec"] == "H265":
                key = "video"
            elif frame["codec"] == "G711_ALAW":
                key = "audio"

        elif frame.get("command") == "0xe":
            key = "heartbeat"

        if key:
            with self.stats_lock:
                self.stats[key]["packets"] += 1
                self.stats[key]["last"] = time.monotonic()

    def check_video_timeout(self, timeout=20):
        with self.stats_lock:
            last = self.stats["video"]["last"]

        if last is None:
            last = self.started

        if time.monotonic() - last > timeout:
            raise ConnectionError(
                f"No video received for {timeout} seconds"
            )

    def health(self):
        with self.stats_lock:
            now = time.monotonic()
            result = {
                "uptime_seconds": round(now - self.started, 1)
            }

            for key, stat in self.stats.items():
                age = (
                    None if stat["last"] is None
                    else round(now - stat["last"], 2)
                )

                result[key] = {
                    "packets": stat["packets"],
                    "last_seen_seconds": age,
                    "healthy": age is not None and age < 15,
                }

        required = ["video", "heartbeat"]

        if self.require_audio:
            required.append("audio")

        result["audio_required"] = self.require_audio

        result["status"] = (
            "healthy"
            if all(result[k]["healthy"] for k in required)
            else "degraded"
        )

        return result

    def ptz(self, direction):
        payload = bytearray(16)
        payload[4] = DIRECTIONS[direction]

        self.send(0x14, bytes(payload))
        print(f"PTZ: {direction}")

    def ir(self, mode):
        payload = bytes([IR_MODES[mode], 0, 0, 0])

        self.send(0x3D, payload)
        print(f"IR mode: {mode}")

    def stop(self):
        if self.stop_at is not None:
            self.ptz("stop")
            self.stop_at = None

    def tick(self):
        now = time.monotonic()

        if self.stop_at is not None:
            if now >= self.stop_at:
                self.stop()

        try:
            action, value, duration, expires = (
                self.queue.get_nowait()
            )
        except Empty:
            return

        if now > expires:
            return

        if action == "ptz":
            self.stop()
            self.ptz(value)

            if value != "stop":
                self.stop_at = time.monotonic() + duration

        elif action == "ir":
            self.ir(value)


@contextmanager
def control_api(sock, packet_builder, sequence, config):

    def send(command, payload):
        sock.sendall(
            packet_builder(command, next(sequence), payload)
        )

    controls = CameraControl(
        send,
        require_audio=config.get("require_audio", True),
    )

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def reply(self, status, data):
            body = json.dumps(data).encode()

            self.send_response(status)
            self.send_header(
                "Content-Type", "application/json"
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            expected = ("Bearer " + config["api_token"]).encode()
            supplied = self.headers.get("Authorization", "").encode()

            return hmac.compare_digest(supplied, expected)

        def do_GET(self):
            if not self.authorized():
                return self.reply(401, {"error": "Unauthorized"})

            if self.path == "/status":
                return self.reply(200, controls.health())

            if self.path == "/health":
                status = controls.health()

                code = (
                    200 if status["status"] == "healthy"
                    else 503
                )

                return self.reply(code, status)

            return self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.authorized():
                return self.reply(401, {"error": "Unauthorized"})

            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "JSON required"})

            try:
                size = int(self.headers.get("Content-Length", 0))

                if not 0 < size <= 1024:
                    raise ValueError("Invalid request size")

                data = json.loads(self.rfile.read(size))

                if self.path == "/ptz":
                    value = data["direction"]
                    duration = float(data.get("duration", 0.35))

                    if value not in DIRECTIONS:
                        raise ValueError("Invalid direction")

                    if not 0.1 <= duration <= 1.0:
                        raise ValueError("Duration must be 0.1-1.0s")

                    action = "ptz"

                elif self.path == "/ir":
                    value = data["mode"]
                    duration = 0

                    if value not in IR_MODES:
                        raise ValueError("Invalid IR mode")

                    action = "ir"

                else:
                    return self.reply(404, {"error": "Not found"})

                controls.queue.put_nowait(
                    (action, value, duration, time.monotonic() + 2)
                )

                self.reply(202, {
                    "status": "queued",
                    "action": action,
                    "value": value
                })

            except Full:
                self.reply(503, {"error": "Control queue full"})

            except (ValueError, KeyError, TypeError):
                self.reply(400, {"error": "Invalid request"})

    server = ThreadingHTTPServer(
        (api_bind(), api_port()), Handler
    )

    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.1},
        daemon=True
    )
    thread.start()

    print(f"Camera Control API: http://{api_bind()}:{api_port()}")

    try:
        yield controls

    finally:
        server.shutdown()
        server.server_close()

        try:
            controls.stop()
        except OSError:
            pass
