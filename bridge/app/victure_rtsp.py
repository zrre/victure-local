import os
import re
import subprocess
import threading

from queue import Queue
from contextlib import contextmanager


def sanitize_log(message):
    return re.sub(
        r"(?i)rtsps?://[^\s]+",
        "[REDACTED_RTSP_URL]",
        message,
    )


def forward_ffmpeg_logs(stream):
    for line in stream:
        print(
            "[ffmpeg] " + sanitize_log(line.rstrip()),
            flush=True,
        )


class PipeWriter:

    def __init__(self, fd):
        self.fd = fd
        self.queue = Queue(maxsize=2048)
        self.error = None

        self.thread = threading.Thread(
            target=self.run,
            daemon=True
        )
        self.thread.start()

    def run(self):
        try:
            while True:
                data = self.queue.get()

                if data is None:
                    break

                view = memoryview(data)

                while view:
                    written = os.write(self.fd, view)
                    view = view[written:]

        except OSError as exc:
            self.error = exc

        finally:
            os.close(self.fd)

    def write(self, data):
        if self.error:
            raise self.error

        self.queue.put(bytes(data), timeout=2)


@contextmanager
def rtsp_output():
    vr, vw = os.pipe()
    ar, aw = os.pipe()

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "warning",

        "-fflags", "+genpts",
        "-use_wallclock_as_timestamps", "1",
        "-framerate", "15",
        "-f", "hevc",
        "-i", f"pipe:{vr}",

        "-f", "alaw",
        "-ar", "8000",
        "-i", f"pipe:{ar}",

        "-map", "0:v:0",
        "-map", "1:a:0",

        "-c:v", "copy",
        "-c:a", "copy",

        "-rtsp_transport", "tcp",
        "-f", "rtsp",
        os.environ.get("RTSP_URL", "rtsp://127.0.0.1:8554/camera")
    ]

    process = subprocess.Popen(
        command,
        pass_fds=(vr, ar),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    log_thread = threading.Thread(
        target=forward_ffmpeg_logs,
        args=(process.stderr,),
        daemon=True,
    )
    log_thread.start()

    os.close(vr)
    os.close(ar)

    video = PipeWriter(vw)
    audio = PipeWriter(aw)

    print("FFmpeg RTSP publisher started")

    try:
        yield video, audio

    finally:
        if process.poll() is None:
            process.terminate()

        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

        for writer in (video, audio):
            try:
                writer.queue.put_nowait(None)
            except Exception:
                pass
