import struct

PROTOCOL_MAGIC = bytes.fromhex("89abcdef113c2b1a")


class VictureProtocol:
    MAX_FRAME_SIZE = 16 * 1024 * 1024

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)

        while len(self.buffer) >= 4:
            size = struct.unpack_from(
                ">I", self.buffer
            )[0]

            if size < 4 or size > self.MAX_FRAME_SIZE:
                raise ValueError(
                    f"Invalid frame size: {size}"
                )

            if len(self.buffer) < size:
                break

            frame = bytes(self.buffer[:size])
            del self.buffer[:size]

            yield self.parse(frame)

    @staticmethod
    def parse(frame):
        result = {
            "size": len(frame),
            "type": "rpc_or_unknown",
            "raw": frame,
        }

        if len(frame) >= 20 and frame[4:8] == PROTOCOL_MAGIC[:4]:
            result["type"] = "control"
            result["command"] = hex(
                int.from_bytes(frame[14:16], "little")
            )

        elif len(frame) >= 16 and frame[4:6] == b"\xaa\x55":
            result["type"] = "media"
            result["codec"] = {
                2: "G711_ALAW",
                5: "H265",
            }.get(frame[6], "unknown")

            result["payload"] = frame[16:]

        return result
