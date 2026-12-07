import json
import os
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_config import load_config, api_url, api_port


class ConfigTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.path = Path(self.tmp.name) / "camera.json"

        self.config = {
            "uid": "test-account",
            "uuid": "a" * 32,
            "secret": "test-secret",
            "api_token": "test-token",
        }

    def load(self):
        self.path.write_text(json.dumps(self.config))

        with patch.dict(
            os.environ,
            {"VICTURE_CONFIG": str(self.path)},
        ):
            return load_config()

    def test_default_payloads(self):
        config = self.load()

        self.assertEqual(
            len(bytes.fromhex(config["live_payload"])), 16
        )
        self.assertEqual(
            len(bytes.fromhex(config["heartbeat_payload"])), 104
        )

    def test_missing_secret(self):
        del self.config["secret"]

        with self.assertRaises(ValueError):
            self.load()

    def test_invalid_payload(self):
        self.config["live_payload"] = "00"

        with self.assertRaises(ValueError):
            self.load()

    def test_custom_payload_preserved(self):
        self.config["live_payload"] = "01" * 16
        self.assertEqual(
            self.load()["live_payload"], "01" * 16
        )

    def test_api_url(self):
        with patch.dict(
            os.environ,
            {"API_BIND": "0.0.0.0", "API_PORT": "9876"},
            clear=True,
        ):
            self.assertEqual(
                api_url(), "http://127.0.0.1:9876"
            )

    def test_invalid_api_port(self):
        with patch.dict(os.environ, {"API_PORT": "70000"}):
            with self.assertRaises(ValueError):
                api_port()



    def test_audio_required_default(self):
        with patch.dict(os.environ):
            os.environ.pop("VICTURE_REQUIRE_AUDIO", None)
            self.assertTrue(self.load()["require_audio"])

    def test_audio_optional(self):
        with patch.dict(os.environ, {
            "VICTURE_REQUIRE_AUDIO": "false"
        }):
            self.assertFalse(self.load()["require_audio"])

    def test_invalid_audio_requirement(self):
        with patch.dict(os.environ, {
            "VICTURE_REQUIRE_AUDIO": "invalid"
        }):
            with self.assertRaises(ValueError):
                self.load()


if __name__ == "__main__":
    unittest.main()
