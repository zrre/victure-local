import sys
import unittest
import subprocess

from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "bridge/app"))
sys.path.insert(0, str(ROOT / "tools"))

from setup_bootstrap import read_frames, extract_template
from victure_crypto import encrypt_rpc
from victure_rpc import (
    build_rpc,
    pack_rpc,
    wrap_rpc,
    encode_protobuf,
)


CAMERA_IP = "192.0.2.10"
SERVER_IP = "192.0.2.20"
CAMERA_ID = bytes(range(32))
SUFFIX = b"unit-test-suffix"
METHOD = b"Getsrv"


class TCPReassemblyTests(unittest.TestCase):

    def test_single_frame(self):
        frame = wrap_rpc(b"test")

        self.assertEqual(
            list(read_frames([(100, frame)])),
            [frame],
        )

    def test_fragmented_frame(self):
        frame = wrap_rpc(b"test payload")

        packets = [
            (100, frame[:2]),
            (102, frame[2:7]),
            (107, frame[7:]),
        ]

        self.assertEqual(list(read_frames(packets)), [frame])

    def test_out_of_order_packets(self):
        frame = wrap_rpc(b"test payload")

        packets = [
            (105, frame[5:]),
            (100, frame[:5]),
        ]

        self.assertEqual(list(read_frames(packets)), [frame])

    def test_retransmission(self):
        frame = wrap_rpc(b"test")

        packets = [
            (100, frame),
            (100, frame),
        ]

        self.assertEqual(list(read_frames(packets)), [frame])

    def test_overlapping_segments(self):
        frame = wrap_rpc(b"test payload")

        packets = [
            (100, frame[:8]),
            (105, frame[5:]),
        ]

        self.assertEqual(list(read_frames(packets)), [frame])

    def test_multiple_frames(self):
        first = wrap_rpc(b"first")
        second = wrap_rpc(b"second")

        packets = [(100, first + second)]

        self.assertEqual(
            list(read_frames(packets)),
            [first, second],
        )

    def test_incomplete_frame(self):
        frame = wrap_rpc(b"test")

        self.assertEqual(
            list(read_frames([(100, frame[:-1])])),
            [],
        )

    def test_gap_discards_partial_frame(self):
        first = wrap_rpc(b"incomplete")
        second = wrap_rpc(b"complete")

        packets = [
            (100, first[:6]),
            (200, second),
        ]

        self.assertEqual(
            list(read_frames(packets)),
            [second],
        )

    def test_invalid_frame_length(self):
        for length in (0, 3, 65537):
            with self.subTest(length=length):
                self.assertEqual(
                    list(read_frames([
                        (100, length.to_bytes(4, "big"))
                    ])),
                    [],
                )


class ExtractTemplateTests(unittest.TestCase):

    def setUp(self):
        suffix_patch = patch(
            "victure_crypto.load_rpc_suffix",
            return_value=SUFFIX,
        )

        suffix_patch.start()
        self.addCleanup(suffix_patch.stop)

    def make_request(self, sequence=12345, camera_id=CAMERA_ID):
        return build_rpc(
            METHOD,
            sequence,
            [(5, 2, camera_id)],
        )

    def make_response(self, sequence=12345, status=0):
        plaintext = encode_protobuf([
            (1, 2, b"synthetic response"),
        ])

        return pack_rpc([
            (4, 2, METHOD),
            (5, 0, sequence),
            (6, 0, status),
            (8, 0, 1),
            (11, 2, encrypt_rpc(
                METHOD, sequence, plaintext
            )),
        ])

    def packet(self, stream, source, sequence, payload):
        return (
            f"{stream}\t{source}\t"
            f"{sequence}\t{payload.hex()}"
        )

    def extract(self, lines):
        output = "\n".join(lines)

        result = subprocess.CompletedProcess(
            args=["tshark"],
            returncode=0,
            stdout=output,
            stderr="",
        )

        with patch(
            "setup_bootstrap.subprocess.run",
            return_value=result,
        ):
            return extract_template(
                Path("synthetic.pcap"),
                CAMERA_IP,
            )

    def test_matching_exchange(self):
        request = self.make_request()
        response = self.make_response()

        result = self.extract([
            self.packet(1, CAMERA_IP, 100, request),
            self.packet(1, SERVER_IP, 500, response),
        ])

        self.assertEqual(result, {
            "version": 1,
            "camera_id_hex": CAMERA_ID.hex(),
            "response_frame_hex": response.hex(),
        })

    def test_fragmented_exchange(self):
        request = self.make_request()
        response = self.make_response()

        result = self.extract([
            self.packet(1, CAMERA_IP, 100, request[:10]),
            self.packet(1, CAMERA_IP, 110, request[10:]),
            self.packet(1, SERVER_IP, 500, response[:15]),
            self.packet(1, SERVER_IP, 515, response[15:]),
        ])

        self.assertEqual(
            result["response_frame_hex"],
            response.hex(),
        )

    def test_missing_response(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.extract([
                self.packet(1, CAMERA_IP, 100,
                            self.make_request()),
            ])

    def test_mismatched_sequence(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.extract([
                self.packet(1, CAMERA_IP, 100,
                            self.make_request(123)),
                self.packet(1, SERVER_IP, 500,
                            self.make_response(456)),
            ])

    def test_mismatched_tcp_stream(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.extract([
                self.packet(1, CAMERA_IP, 100,
                            self.make_request()),
                self.packet(2, SERVER_IP, 500,
                            self.make_response()),
            ])

    def test_unsuccessful_response(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.extract([
                self.packet(1, CAMERA_IP, 100,
                            self.make_request()),
                self.packet(1, SERVER_IP, 500,
                            self.make_response(status=1)),
            ])

    def test_invalid_camera_identity(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.extract([
                self.packet(1, CAMERA_IP, 100,
                            self.make_request(camera_id=b"bad")),
                self.packet(1, SERVER_IP, 500,
                            self.make_response()),
            ])


if __name__ == "__main__":
    unittest.main()
