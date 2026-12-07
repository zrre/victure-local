#!/usr/bin/env python3

import argparse
import os
from pathlib import Path



MARKER = b"%s%u%s\x00"
SUFFIX_LENGTH = 12


def extract_suffix(library):
    offset = library.find(MARKER)

    if offset == -1:
        raise ValueError("RPC marker not found")

    if library.find(MARKER, offset + 1) != -1:
        raise ValueError("Multiple RPC markers found")

    start = offset + len(MARKER)
    end = library.find(b"\x00", start)

    if end == -1:
        raise ValueError("RPC suffix terminator not found")

    suffix = library[start:end]

    if len(suffix) != SUFFIX_LENGTH:
        raise ValueError("Unexpected RPC suffix length")

    return suffix


def main():
    parser = argparse.ArgumentParser(
        description="Extract Victure RPC suffix from a supported SDK build."
    )

    parser.add_argument("library", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("private/rpc-suffix.bin"),
    )

    args = parser.parse_args()

    library = args.library.read_bytes()

    try:
        suffix = extract_suffix(library)
    except ValueError as exc:
        parser.error(str(exc))

    os.umask(0o077)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("xb") as output:
        output.write(suffix)

    args.output.chmod(0o600)

    print(f"RPC suffix extracted: {len(suffix)} bytes")
    print(f"Saved to: {args.output}")


if __name__ == "__main__":
    main()
