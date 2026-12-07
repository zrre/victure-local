"""Default media payloads for the tested PC530 protocol."""

import struct

PROTOCOL_MAGIC = bytes.fromhex("89abcdef113c2b1a")


def build_live_payload():
    payload = bytearray(16)
    payload[8] = 100
    payload[10] = 1
    return bytes(payload)


def build_heartbeat_payload():
    # The tested PC530 heartbeat payload contains an inner
    # control header. The streaming layer wraps this 104-byte
    # payload in an outer control packet.
    # Preserve this wire format for firmware compatibility.
    return (
        struct.pack(">I", 104)
        + PROTOCOL_MAGIC
        + b"\x50\x00"
        + struct.pack("<H", 0x0e)
        + bytes(88)
    )
