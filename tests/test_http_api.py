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

from victure_control_v4 import control_api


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

    def request(self, endpoint, token="test-token"):
        port = self.server.server_address[1]

        request = Request(
            f"http://127.0.0.1:{port}/{endpoint}",
            headers={
                "Authorization": f"Bearer {token}"
            },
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


if __name__ == "__main__":
    unittest.main()
