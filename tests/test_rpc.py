import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from victure_rpc import (
    read_varint,
    encode_varint,
    parse_protobuf,
    encode_protobuf,
    as_dict,
    wrap_rpc,
    pack_rpc,
    unpack_rpc,
    unpack_rpc_fields,
)


class VarintTests(unittest.TestCase):

    def test_known_vectors(self):
        vectors = {
            0: "00",
            1: "01",
            127: "7f",
            128: "8001",
            150: "9601",
            300: "ac02",
            16384: "808001",
        }

        for value, expected in vectors.items():
            with self.subTest(value=value):
                encoded = bytes.fromhex(expected)
                self.assertEqual(encode_varint(value), encoded)
                self.assertEqual(
                    read_varint(encoded, 0),
                    (value, len(encoded))
                )

    def test_roundtrip(self):
        for value in (0, 255, 65535, 2**32 - 1, 2**64 - 1):
            with self.subTest(value=value):
                encoded = encode_varint(value)
                self.assertEqual(
                    read_varint(encoded, 0),
                    (value, len(encoded))
                )

    def test_negative_varint(self):
        with self.assertRaises(ValueError):
            encode_varint(-1)

    def test_truncated_varint(self):
        with self.assertRaises(ValueError):
            read_varint(b"\x80", 0)

    def test_oversized_varint(self):
        with self.assertRaises(ValueError):
            read_varint(b"\x80" * 11, 0)


class ProtobufTests(unittest.TestCase):

    def test_known_vector(self):
        fields = [
            (1, 0, 150),
            (2, 2, b"test"),
        ]

        encoded = bytes.fromhex(
            "089601120474657374"
        )

        self.assertEqual(encode_protobuf(fields), encoded)
        self.assertEqual(parse_protobuf(encoded), fields)

    def test_all_supported_wire_types(self):
        fields = [
            (1, 0, 65535),
            (2, 1, bytes(range(8))),
            (3, 2, b"Victure test"),
            (4, 5, bytes(range(4))),
        ]

        self.assertEqual(
            parse_protobuf(encode_protobuf(fields)),
            fields
        )

    def test_repeated_fields(self):
        fields = [
            (1, 2, b"first"),
            (1, 2, b"second"),
        ]

        self.assertEqual(
            parse_protobuf(encode_protobuf(fields)),
            fields
        )

    def test_empty_message(self):
        self.assertEqual(encode_protobuf([]), b"")
        self.assertEqual(parse_protobuf(b""), [])

    def test_invalid_field_number(self):
        with self.assertRaises(ValueError):
            parse_protobuf(b"\x00")

    def test_truncated_field(self):
        with self.assertRaises(ValueError):
            parse_protobuf(b"\x0a\x05abc")

    def test_truncated_fixed_field(self):
        with self.assertRaises(ValueError):
            parse_protobuf(b"\x09\x00")

    def test_unsupported_wire_type(self):
        with self.assertRaises(ValueError):
            parse_protobuf(b"\x0b")



class RPCFrameTests(unittest.TestCase):

    def test_known_framed_vector(self):
        fields = [
            (1, 0, 150),
            (2, 2, b"test"),
        ]

        expected = bytes.fromhex(
            "0000000d089601120474657374"
        )

        self.assertEqual(pack_rpc(fields), expected)
        self.assertEqual(unpack_rpc_fields(expected), fields)
        self.assertEqual(
            unpack_rpc(expected),
            {1: 150, 2: b"test"}
        )

    def test_wrap_rpc(self):
        self.assertEqual(
            wrap_rpc(b"abc"),
            bytes.fromhex("00000007616263")
        )

    def test_empty_frame(self):
        self.assertEqual(pack_rpc([]), bytes.fromhex("00000004"))
        self.assertEqual(unpack_rpc_fields(pack_rpc([])), [])

    def test_repeated_fields_preserved(self):
        fields = [
            (1, 2, b"first"),
            (2, 0, 42),
            (1, 2, b"second"),
        ]

        self.assertEqual(
            unpack_rpc_fields(pack_rpc(fields)),
            fields
        )

    def test_dictionary_last_value_wins(self):
        fields = [
            (1, 2, b"first"),
            (1, 2, b"second"),
        ]

        self.assertEqual(as_dict(fields), {1: b"second"})

    def test_incomplete_frame(self):
        with self.assertRaises(ValueError):
            unpack_rpc_fields(b"\\x00\\x00")

    def test_invalid_length(self):
        for raw in (
            bytes.fromhex("00000003"),
            bytes.fromhex("00000008"),
            bytes.fromhex("00000004616263"),
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    unpack_rpc_fields(raw)


if __name__ == "__main__":
    unittest.main()
