import sys
import unittest

from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

import victure_stream_local as stream

from victure_control_v4 import CameraControl


class StreamTests(unittest.TestCase):

    def test_video_watchdog_with_active_audio(self):
        config = {
            "uid": "test-uid",
            "uuid": "test-uuid",
            "secret": "test-secret",
            "live_payload": "",
            "heartbeat_payload": "",
        }

        sock = Mock()
        video = Mock()
        audio = Mock()

        with patch("time.monotonic", return_value=100) as clock:
            controls = CameraControl(
                Mock(),
                require_audio=False,
            )

            def receive_frames(sock, parser, seconds, heartbeat=None):
                if heartbeat is None:
                    yield {
                        "type": "control",
                        "command": "0x99",
                        "size": 21,
                    }
                    return

                clock.return_value = 121

                yield {
                    "type": "media",
                    "codec": "G711_ALAW",
                    "payload": b"audio",
                }

                heartbeat()

                self.fail(
                    "Streaming continued despite video timeout"
                )

            with (
                patch.object(
                    stream, "open_local",
                    return_value=nullcontext(sock),
                ),
                patch.object(
                    stream, "rtsp_output",
                    return_value=nullcontext((video, audio)),
                ),
                patch.object(
                    stream, "control_api",
                    return_value=nullcontext(controls),
                ),
                patch.object(
                    stream, "receive_frames",
                    side_effect=receive_frames,
                ),
                patch("builtins.print") as logger,
            ):
                stream.main(config)

            audio.write.assert_called_once_with(b"audio")
            video.write.assert_not_called()

            self.assertTrue(any(
                "No video received for 20 seconds" in str(call)
                for call in logger.call_args_list
            ))


if __name__ == "__main__":
    unittest.main()
