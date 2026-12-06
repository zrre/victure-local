import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_rtsp import sanitize_log


class LoggingTests(unittest.TestCase):

    def test_rtsp_credentials_removed(self):
        message = (
            "Output #0 to "
            "'rtsp://testuser:testpassword@192.0.2.10:8554/camera'"
        )

        result = sanitize_log(message)

        self.assertNotIn("testuser", result)
        self.assertNotIn("testpassword", result)
        self.assertIn("[REDACTED_RTSP_URL]", result)

    def test_normal_message_preserved(self):
        message = "Non-monotonic DTS"
        self.assertEqual(sanitize_log(message), message)

    def test_secure_rtsp_url(self):
        result = sanitize_log(
            "Failed: rtsps://user:password@example.test/stream"
        )
        self.assertNotIn("password", result)
        self.assertIn("[REDACTED_RTSP_URL]", result)


if __name__ == "__main__":
    unittest.main()
