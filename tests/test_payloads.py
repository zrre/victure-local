import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_payloads import (
    build_live_payload,
    build_heartbeat_payload,
)


class PayloadTests(unittest.TestCase):

    def test_live_payload(self):
        expected = bytes.fromhex(
            "00000000000000006400010000000000"
        )
        self.assertEqual(build_live_payload(), expected)

    def test_heartbeat_payload(self):
        expected = bytes.fromhex(
            "0000006889abcdef113c2b1a50000e00"
        ) + bytes(88)

        self.assertEqual(build_heartbeat_payload(), expected)
        self.assertEqual(len(expected), 104)


if __name__ == "__main__":
    unittest.main()
