#!/usr/bin/env python3

import argparse
import os
from pathlib import Path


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

    marker = b"%s%u%s\x00"
    offset = 0x78ebe8

    if library[offset:offset + len(marker)] != marker:
        parser.error("Unsupported SDK build")

    start = offset + len(marker)
    end = library.find(b"\x00", start)

    if end == -1:
        parser.error("RPC suffix terminator not found")

    suffix = library[start:end]

    if len(suffix) != 12:
        parser.error("Unexpected RPC suffix length")

    os.umask(0o077)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("xb") as output:
        output.write(suffix)

    args.output.chmod(0o600)

    print(f"RPC suffix extracted: {len(suffix)} bytes")
    print(f"Saved to: {args.output}")


if __name__ == "__main__":
    main()
