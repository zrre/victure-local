import sys
import struct
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_protocol import VictureProtocol


def frame(body):
    return struct.pack(">I", len(body) + 4) + body


CONTROL = bytes.fromhex(
    "0000001589abcdef113c2b1a5000990000000001a5"
)

VIDEO_PAYLOAD = bytes.fromhex("000000014001")
AUDIO_PAYLOAD = bytes.fromhex("d5d55555")

VIDEO = frame(
    b"\xaa\x55\x05" + bytes(9) + VIDEO_PAYLOAD
)

AUDIO = frame(
    b"\xaa\x55\x02" + bytes(9) + AUDIO_PAYLOAD
)


class ProtocolTests(unittest.TestCase):

    def test_control_frame(self):
        parser = VictureProtocol()
        result = list(parser.feed(CONTROL))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["type"], "control")
        self.assertEqual(result[0]["command"], "0x99")
        self.assertEqual(result[0]["size"], 21)

    def test_video_frame(self):
        parser = VictureProtocol()
        result = list(parser.feed(VIDEO))[0]

        self.assertEqual(result["type"], "media")
        self.assertEqual(result["codec"], "H265")
        self.assertEqual(result["payload"], VIDEO_PAYLOAD)

    def test_audio_frame(self):
        parser = VictureProtocol()
        result = list(parser.feed(AUDIO))[0]

        self.assertEqual(result["type"], "media")
        self.assertEqual(result["codec"], "G711_ALAW")
        self.assertEqual(result["payload"], AUDIO_PAYLOAD)

    def test_fragmented_header(self):
        parser = VictureProtocol()

        self.assertEqual(list(parser.feed(CONTROL[:2])), [])
        self.assertEqual(list(parser.feed(CONTROL[2:4])), [])

        result = list(parser.feed(CONTROL[4:]))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["raw"], CONTROL)

    def test_fragmented_payload(self):
        parser = VictureProtocol()

        self.assertEqual(list(parser.feed(VIDEO[:18])), [])

        result = list(parser.feed(VIDEO[18:]))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["payload"], VIDEO_PAYLOAD)

    def test_byte_by_byte(self):
        parser = VictureProtocol()
        result = []

        for byte in CONTROL:
            result.extend(parser.feed(bytes([byte])))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["raw"], CONTROL)
        self.assertEqual(len(parser.buffer), 0)

    def test_multiple_frames(self):
        parser = VictureProtocol()

        result = list(parser.feed(CONTROL + VIDEO + AUDIO))

        self.assertEqual(len(result), 3)
        self.assertEqual(
            [item["type"] for item in result],
            ["control", "media", "media"]
        )

    def test_complete_and_partial_frame(self):
        parser = VictureProtocol()

        result = list(parser.feed(CONTROL + VIDEO[:10]))
        self.assertEqual(len(result), 1)
        self.assertEqual(len(parser.buffer), 10)

        result = list(parser.feed(VIDEO[10:]))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["codec"], "H265")

    def test_unknown_frame(self):
        parser = VictureProtocol()
        result = list(parser.feed(frame(b"test")))[0]

        self.assertEqual(result["type"], "rpc_or_unknown")

    def test_invalid_frame_size(self):
        for size in (0, 1, 3, VictureProtocol.MAX_FRAME_SIZE + 1):
            with self.subTest(size=size):
                parser = VictureProtocol()

                with self.assertRaises(ValueError):
                    list(parser.feed(struct.pack(">I", size)))


if __name__ == "__main__":
    unittest.main()
