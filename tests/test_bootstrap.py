import io
import json
import os
import sys
import tempfile
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "bridge/app"))
sys.path.insert(0, str(ROOT / "bootstrap"))

from victure_crypto import encrypt_rpc, decrypt_rpc

from victure_rpc import (
    as_dict,
    build_rpc,
    encode_protobuf,
    pack_rpc,
    unpack_rpc_fields,
)

with patch.dict(os.environ, {
    "VICTURE_CAMERA_IP": "192.0.2.10"
}):
    from victure_getsrv import (
        load_template,
        build_response,
        recv_exact,
        GetsrvHandler,
    )


CAMERA_IP = "192.0.2.10"
CAMERA_ID = bytes(range(32))
SUFFIX = b"unit-test-suffix"
METHOD = b"Getsrv"

PLAINTEXT = encode_protobuf([
    (1, 0, 42),
    (2, 2, b"synthetic response"),
])


class BootstrapTests(unittest.TestCase):

    def setUp(self):
        suffix_patch = patch(
            "victure_crypto.load_rpc_suffix",
            return_value=SUFFIX,
        )

        suffix_patch.start()
        self.addCleanup(suffix_patch.stop)

        self.fields = [
            (4, 2, METHOD),
            (5, 0, 100),
            (6, 0, 0),
            (8, 0, 1),
            (11, 2, encrypt_rpc(METHOD, 100, PLAINTEXT)),
            (14, 0, 0),
        ]

        self.template = (self.fields, PLAINTEXT)

    def load_fixture(self, **changes):
        data = {
            "version": 1,
            "camera_id_hex": CAMERA_ID.hex(),
            "response_frame_hex": pack_rpc(self.fields).hex(),
        }

        data.update(changes)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "template.json"
            path.write_text(json.dumps(data))

            return load_template(path)

    def test_load_template(self):
        camera_id, template = self.load_fixture()

        self.assertEqual(camera_id, CAMERA_ID)
        self.assertEqual(template, self.template)

    def test_invalid_template_version(self):
        with self.assertRaises(ValueError):
            self.load_fixture(version=2)

    def test_invalid_camera_identity(self):
        with self.assertRaises(ValueError):
            self.load_fixture(camera_id_hex="0102")

    def test_invalid_response_method(self):
        self.fields[0] = (4, 2, b"Invalid")

        with self.assertRaises(ValueError):
            self.load_fixture()

    def test_invalid_response_status(self):
        self.fields[2] = (6, 0, 1)

        with self.assertRaises(ValueError):
            self.load_fixture()

    def test_response_sequence(self):
        response = build_response(54321, self.template)
        outer = as_dict(unpack_rpc_fields(response))

        self.assertEqual(outer[4], METHOD)
        self.assertEqual(outer[5], 54321)
        self.assertEqual(outer[6], 0)

        self.assertEqual(
            decrypt_rpc(METHOD, 54321, outer[11]),
            PLAINTEXT,
        )

    def test_response_preserves_fields(self):
        self.fields.append((14, 0, 99))

        response = build_response(200, self.template)
        fields = unpack_rpc_fields(response)

        original = [
            field for field in self.fields
            if field[0] not in (5, 11)
        ]

        updated = [
            field for field in fields
            if field[0] not in (5, 11)
        ]

        self.assertEqual(updated, original)

    def test_response_does_not_modify_template(self):
        original = list(self.fields)

        build_response(200, self.template)
        build_response(300, self.template)

        self.assertEqual(self.fields, original)

    def test_recv_exact_fragmented(self):
        sock = Mock()
        sock.recv.side_effect = [b"a", b"bc", b"def"]

        self.assertEqual(recv_exact(sock, 6), b"abcdef")

    def test_recv_exact_connection_closed(self):
        sock = Mock()
        sock.recv.side_effect = [b"a", b""]

        with self.assertRaises(EOFError):
            recv_exact(sock, 6)

    def invoke_handler(
        self,
        camera_id=CAMERA_ID,
        source=CAMERA_IP,
        method=METHOD,
    ):
        request = build_rpc(
            method,
            12345,
            [(5, 2, camera_id)],
        )

        buffer = io.BytesIO(request)

        sock = Mock()
        sock.recv.side_effect = (
            lambda size: buffer.read(min(size, 3))
        )

        server = SimpleNamespace(
            camera_id=CAMERA_ID,
            template=self.template,
        )

        with patch("builtins.print"):
            GetsrvHandler(sock, (source, 12345), server)

        return sock

    def test_handler_valid_request(self):
        sock = self.invoke_handler()

        sock.sendall.assert_called_once()

        response = sock.sendall.call_args.args[0]
        outer = as_dict(unpack_rpc_fields(response))

        self.assertEqual(outer[5], 12345)

        self.assertEqual(
            decrypt_rpc(METHOD, 12345, outer[11]),
            PLAINTEXT,
        )

    def test_handler_wrong_camera_identity(self):
        sock = self.invoke_handler(camera_id=bytes(32))
        sock.sendall.assert_not_called()

    def test_handler_wrong_source(self):
        sock = self.invoke_handler(source="192.0.2.20")

        sock.recv.assert_not_called()
        sock.sendall.assert_not_called()

    def test_handler_wrong_method(self):
        sock = self.invoke_handler(method=b"Invalid")
        sock.sendall.assert_not_called()


if __name__ == "__main__":
    unittest.main()
