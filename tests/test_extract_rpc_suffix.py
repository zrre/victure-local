import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "tools"))

from extract_rpc_suffix import extract_suffix, MARKER


SUFFIX = b"123456789abc"


class ExtractSuffixTests(unittest.TestCase):

    def test_arbitrary_offsets(self):
        for offset in (0, 64, 4096, 100000):
            with self.subTest(offset=offset):
                library = (
                    bytes(offset)
                    + MARKER
                    + SUFFIX
                    + bytes(1)
                    + b"other data"
                )

                self.assertEqual(
                    extract_suffix(library),
                    SUFFIX
                )

    def test_missing_marker(self):
        with self.assertRaisesRegex(ValueError, "marker not found"):
            extract_suffix(b"unsupported SDK")

    def test_duplicate_marker(self):
        library = (
            MARKER + SUFFIX + bytes(1)
        ) * 2

        with self.assertRaisesRegex(ValueError, "Multiple"):
            extract_suffix(library)

    def test_missing_terminator(self):
        with self.assertRaisesRegex(ValueError, "terminator"):
            extract_suffix(MARKER + SUFFIX)

    def test_short_suffix(self):
        with self.assertRaisesRegex(ValueError, "length"):
            extract_suffix(MARKER + b"short" + bytes(1))

    def test_long_suffix(self):
        with self.assertRaisesRegex(ValueError, "length"):
            extract_suffix(MARKER + SUFFIX + b"x" + bytes(1))

    def test_empty_suffix(self):
        with self.assertRaisesRegex(ValueError, "length"):
            extract_suffix(MARKER + bytes(1))

    def test_cli_output_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            library = directory / "sdk.so"
            output = directory / "private" / "suffix.bin"

            library.write_bytes(MARKER + SUFFIX + bytes(1))

            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/extract_rpc_suffix.py"),
                    str(library),
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), SUFFIX)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(SUFFIX.decode(), result.stdout)

    def test_cli_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            library = directory / "sdk.so"
            output = directory / "suffix.bin"

            library.write_bytes(MARKER + SUFFIX + bytes(1))
            output.write_bytes(b"existing data")

            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/extract_rpc_suffix.py"),
                    str(library),
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), b"existing data")


if __name__ == "__main__":
    unittest.main()
