import sys
import unittest

from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_control_v4 import CameraControl


VIDEO = {"type": "media", "codec": "H265"}
AUDIO = {"type": "media", "codec": "G711_ALAW"}
HEARTBEAT = {"type": "control", "command": "0xe"}


class HealthTests(unittest.TestCase):

    def setUp(self):
        clock = patch("victure_control_v4.time.monotonic")
        self.clock = clock.start()
        self.clock.return_value = 100
        self.addCleanup(clock.stop)

    def make_controls(self, require_audio=True):
        return CameraControl(
            Mock(),
            require_audio=require_audio,
        )

    def test_all_streams_healthy(self):
        controls = self.make_controls()

        for frame in (VIDEO, AUDIO, HEARTBEAT):
            controls.observe(frame)

        status = controls.health()

        self.assertEqual(status["status"], "healthy")
        self.assertTrue(status["audio_required"])

    def test_missing_required_audio(self):
        controls = self.make_controls()

        controls.observe(VIDEO)
        controls.observe(HEARTBEAT)

        self.assertEqual(
            controls.health()["status"], "degraded"
        )

    def test_missing_optional_audio(self):
        controls = self.make_controls(require_audio=False)

        controls.observe(VIDEO)
        controls.observe(HEARTBEAT)

        status = controls.health()

        self.assertEqual(status["status"], "healthy")
        self.assertFalse(status["audio_required"])
        self.assertFalse(status["audio"]["healthy"])

    def test_missing_heartbeat(self):
        controls = self.make_controls(require_audio=False)
        controls.observe(VIDEO)

        self.assertEqual(
            controls.health()["status"], "degraded"
        )

    def test_audio_cannot_mask_video_timeout(self):
        controls = self.make_controls()

        controls.observe(VIDEO)

        self.clock.return_value = 121
        controls.observe(AUDIO)
        controls.observe(HEARTBEAT)

        with self.assertRaisesRegex(
            ConnectionError, "No video received"
        ):
            controls.check_video_timeout()

    def test_initial_video_timeout(self):
        controls = self.make_controls()
        self.clock.return_value = 121

        with self.assertRaises(ConnectionError):
            controls.check_video_timeout()

    def test_fresh_video_prevents_timeout(self):
        controls = self.make_controls(require_audio=False)

        self.clock.return_value = 119
        controls.observe(VIDEO)

        self.clock.return_value = 130
        controls.check_video_timeout()


if __name__ == "__main__":
    unittest.main()
