import json
import sys
import unittest

from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_control_v4 import (
    control_api,
    persistent_control_api,
)


class HTTPAPITests(unittest.TestCase):

    def setUp(self):
        self.server = None
        self.opener = build_opener(ProxyHandler({}))

    def make_server(self, address, handler):
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            handler,
        )
        return self.server

    def request(self, endpoint, token="test-token", data=None):
        port = self.server.server_address[1]

        request = Request(
            f"http://127.0.0.1:{port}/{endpoint}",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            },
            data=(
                json.dumps(data).encode()
                if data is not None else None
            ),
        )

        try:
            with self.opener.open(request, timeout=5) as response:
                return response.status, json.load(response)

        except HTTPError as exc:
            return exc.code, json.load(exc)

    def api(self):
        return control_api(
            Mock(),
            Mock(),
            iter(range(100)),
            {
                "api_token": "test-token",
                "require_audio": False,
            },
        )

    def test_degraded_health_returns_503(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.api():
                code, body = self.request("health")

                self.assertEqual(code, 503)
                self.assertEqual(body["status"], "degraded")

    def test_degraded_status_returns_200(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.api():
                code, body = self.request("status")

                self.assertEqual(code, 200)
                self.assertEqual(body["status"], "degraded")

    def test_status_requires_authentication(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.api():
                code, body = self.request(
                    "status", token="wrong-token"
                )

                self.assertEqual(code, 401)



    def persistent_api(self):
        return persistent_control_api({
            "api_token": "test-token",
            "require_audio": False,
        })

    def test_offline_status(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                code, body = self.request("status")

                self.assertEqual(code, 200)
                self.assertEqual(body["status"], "offline")
                self.assertFalse(body["session_connected"])

    def test_offline_health(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                code, body = self.request("health")

                self.assertEqual(code, 503)
                self.assertEqual(body["status"], "offline")

    def test_offline_liveness(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                code, body = self.request("live")

                self.assertEqual(code, 200)
                self.assertEqual(body["status"], "alive")

    def test_offline_ptz_rejected(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                code, body = self.request(
                    "ptz", data={"direction": "left"}
                )

                self.assertEqual(code, 503)
                self.assertEqual(body["error"], "Camera offline")

    def test_offline_ir_rejected(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                code, body = self.request(
                    "ir", data={"mode": "night"}
                )

                self.assertEqual(code, 503)

    def test_api_survives_reconnect(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ) as factory:
            with self.persistent_api() as api:
                original_address = self.server.server_address

                for _ in range(2):
                    with api.session(
                        Mock(), Mock(), iter(range(100))
                    ) as controls:
                        controls.observe({
                            "type": "media",
                            "codec": "H265",
                        })

                        controls.observe({
                            "type": "control",
                            "command": "0xe",
                        })

                        code, body = self.request("health")

                        self.assertEqual(code, 200)
                        self.assertEqual(body["status"], "healthy")
                        self.assertTrue(body["session_connected"])

                    code, body = self.request("status")

                    self.assertEqual(code, 200)
                    self.assertEqual(body["status"], "offline")
                    self.assertEqual(
                        self.server.server_address,
                        original_address,
                    )

                factory.assert_called_once()

    def test_commands_not_replayed_after_reconnect(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api() as api:
                with api.session(
                    Mock(), Mock(), iter(range(100))
                ) as first:
                    code, body = self.request(
                        "ptz", data={"direction": "left"}
                    )

                    self.assertEqual(code, 202)
                    self.assertEqual(first.queue.qsize(), 1)

                with api.session(
                    Mock(), Mock(), iter(range(100))
                ) as second:
                    self.assertTrue(second.queue.empty())

    def test_offline_api_requires_authentication(self):
        with patch(
            "victure_control_v4.ThreadingHTTPServer",
            side_effect=self.make_server,
        ):
            with self.persistent_api():
                for endpoint in ("health", "status", "live"):
                    with self.subTest(endpoint=endpoint):
                        code, body = self.request(
                            endpoint, token="invalid"
                        )

                        self.assertEqual(code, 401)


if __name__ == "__main__":
    unittest.main()
