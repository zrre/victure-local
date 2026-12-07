import os
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "bridge/app")
)

from twofish import Twofish

from victure_crypto import (
    encrypt_rpc,
    decrypt_rpc,
    load_rpc_suffix,
)

from victure_rpc import (
    build_rpc,
    parse_protobuf,
)


SUFFIX = b"unit-test-suffix"
METHOD = b"Getsrv"
SEQUENCE = 12345


class CryptoTests(unittest.TestCase):

    def test_twofish_known_vector(self):
        cipher = Twofish(bytes(32))

        expected = bytes.fromhex(
            "57ff739d4dc92c1bd7fc01700cc8216f"
        )

        self.assertEqual(
            cipher.encrypt(bytes(16)),
            expected
        )
        self.assertEqual(
            cipher.decrypt(expected),
            bytes(16)
        )

    def test_rpc_known_vector(self):
        # Independently generated with libgcrypt.
        plaintext = bytes.fromhex(
            "089601120374657374"
        )

        expected = bytes.fromhex(
            "eb9f7d2e52f251be6a81bafc184f1549"
        )

        self.assertEqual(
            encrypt_rpc(
                METHOD, SEQUENCE, plaintext,
                suffix=SUFFIX
            ),
            expected
        )

        self.assertEqual(
            decrypt_rpc(
                METHOD, SEQUENCE, expected,
                suffix=SUFFIX
            ),
            plaintext
        )

    def test_roundtrip(self):
        for size in (0, 1, 15, 16, 17, 31, 32, 256):
            with self.subTest(size=size):
                plaintext = bytes(range(size))

                encrypted = encrypt_rpc(
                    METHOD, SEQUENCE, plaintext,
                    suffix=SUFFIX
                )

                self.assertEqual(len(encrypted) % 16, 0)

                self.assertEqual(
                    decrypt_rpc(
                        METHOD, SEQUENCE, encrypted,
                        suffix=SUFFIX
                    ),
                    plaintext
                )

    def test_sequence_changes_ciphertext(self):
        plaintext = b"test"

        first = encrypt_rpc(
            METHOD, 1, plaintext, suffix=SUFFIX
        )

        second = encrypt_rpc(
            METHOD, 2, plaintext, suffix=SUFFIX
        )

        self.assertNotEqual(first, second)

    def test_invalid_ciphertext_length(self):
        for data in (b"", b"\x00", bytes(17)):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    decrypt_rpc(
                        METHOD, SEQUENCE, data,
                        suffix=SUFFIX
                    )

    def test_invalid_padding(self):
        with patch("victure_crypto.Twofish") as cipher:
            cipher.return_value.decrypt.return_value = bytes(16)

            with self.assertRaisesRegex(ValueError, "padding"):
                decrypt_rpc(
                    METHOD, SEQUENCE, bytes(16),
                    suffix=SUFFIX
                )

    def test_empty_explicit_suffix(self):
        with self.assertRaises(ValueError):
            encrypt_rpc(
                METHOD, SEQUENCE, b"test",
                suffix=b""
            )

    def test_rpc_envelope(self):
        fields = [
            (1, 0, 150),
            (2, 2, b"synthetic data"),
        ]

        with patch(
            "victure_crypto.load_rpc_suffix",
            return_value=SUFFIX
        ):
            raw = build_rpc(METHOD, SEQUENCE, fields)

        self.assertEqual(
            int.from_bytes(raw[:4], "big"),
            len(raw)
        )

        outer = {
            tag: value
            for tag, wire, value in parse_protobuf(raw[4:])
        }

        self.assertEqual(outer[4], METHOD)
        self.assertEqual(outer[5], SEQUENCE)
        self.assertEqual(outer[8], 1)

        plaintext = decrypt_rpc(
            METHOD, SEQUENCE, outer[11],
            suffix=SUFFIX
        )

        self.assertEqual(
            parse_protobuf(plaintext),
            fields
        )


class SuffixTests(unittest.TestCase):

    def setUp(self):
        load_rpc_suffix.cache_clear()
        self.addCleanup(load_rpc_suffix.cache_clear)

    def test_load_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "suffix.bin"
            path.write_bytes(SUFFIX)

            with patch.dict(os.environ, {
                "VICTURE_RPC_SUFFIX_FILE": str(path)
            }):
                self.assertEqual(load_rpc_suffix(), SUFFIX)

    def test_missing_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.bin"

            with patch.dict(os.environ, {
                "VICTURE_RPC_SUFFIX_FILE": str(path)
            }):
                with self.assertRaises(FileNotFoundError):
                    load_rpc_suffix()

    def test_empty_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.bin"
            path.touch()

            with patch.dict(os.environ, {
                "VICTURE_RPC_SUFFIX_FILE": str(path)
            }):
                with self.assertRaises(ValueError):
                    load_rpc_suffix()


if __name__ == "__main__":
    unittest.main()
