import argparse
import hmac
import socketserver
import struct
import json
import os
from pathlib import Path

from victure_rpc import parse_protobuf, encode_protobuf
from victure_crypto import decrypt_rpc, encrypt_rpc

CAMERA_IP = os.environ["VICTURE_CAMERA_IP"]
PORT = 9000
METHOD = b"Getsrv"


def as_dict(fields):
    return {field: value for field, wire, value in fields}


def unpack(raw):
    if len(raw) < 4:
        raise ValueError("Incomplete RPC frame")

    if struct.unpack(">I", raw[:4])[0] != len(raw):
        raise ValueError("Invalid RPC frame length")

    return parse_protobuf(raw[4:])


def pack(fields):
    body = encode_protobuf(fields)
    return struct.pack(">I", len(body) + 4) + body


def load_template(path):
    data = json.loads(Path(path).read_text())
    if data.get("version") != 1:
        raise ValueError("Unsupported template version")
    camera_id = bytes.fromhex(data["camera_id_hex"])
    if len(camera_id) != 32:
        raise ValueError("Invalid camera identity length")
    fields = unpack(bytes.fromhex(data["response_frame_hex"]))
    outer = as_dict(fields)
    if outer.get(4) != METHOD or outer.get(6) != 0 or outer.get(8) != 1:
        raise ValueError("Invalid Getsrv response template")
    plaintext = decrypt_rpc(METHOD, outer[5], outer[11])
    return camera_id, (fields, plaintext)


def recv_exact(sock, size):
    data = bytearray()

    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError("Connection closed")
        data.extend(chunk)

    return bytes(data)


def build_response(sequence, template):
    fields, plaintext = template

    ciphertext = encrypt_rpc(
        METHOD, sequence, plaintext
    )

    response_fields = []

    for field, wire, value in fields:
        if field == 5:
            value = sequence
        elif field == 11:
            value = ciphertext

        response_fields.append((field, wire, value))

    return pack(response_fields)


class GetsrvHandler(socketserver.BaseRequestHandler):

    def handle(self):
        src, port = self.client_address

        if src != CAMERA_IP:
            return

        self.request.settimeout(5)

        try:
            header = recv_exact(self.request, 4)
            length = struct.unpack(">I", header)[0]

            if not 4 <= length <= 4096:
                raise ValueError("Invalid request size")

            raw = header + recv_exact(
                self.request, length - 4
            )

            outer = as_dict(unpack(raw))

            if outer.get(4) != METHOD:
                raise ValueError("Unsupported RPC method")

            if outer.get(8) != 1:
                raise ValueError("Unexpected encryption mode")

            sequence = outer[5]

            plaintext = decrypt_rpc(
                METHOD, sequence, outer[11]
            )

            inner = as_dict(parse_protobuf(plaintext))

            if not hmac.compare_digest(
                inner.get(5, b""),
                self.server.camera_id
            ):
                raise ValueError("Camera identity mismatch")

            print(
                f"[REQUEST] {src}:{port} "
                f"Getsrv seq={sequence} size={length}",
                flush=True
            )

            response = build_response(
                sequence, self.server.template
            )

            self.request.sendall(response)

            print(
                f"[RESPONSE] Getsrv seq={sequence} "
                f"size={len(response)} "
                f"upstream=none",
                flush=True
            )

        except Exception as exc:
            print(f"[ERROR] {type(exc).__name__}: {exc}",
                  flush=True)


class GetsrvServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument(
        "--template",
        default="/app/private/getsrv-template.json"
    )
    args = parser.parse_args()

    camera_id, template = load_template(args.template)

    # Verify encryption and encoding before listening.
    test_sequence = 123456

    response = build_response(
        test_sequence, template
    )

    outer = as_dict(unpack(response))

    assert outer[5] == test_sequence
    assert decrypt_rpc(
        METHOD, test_sequence, outer[11]
    ) == template[1]

    print("[OK] Getsrv template loaded")
    print("[OK] Encryption/encoding self-test passed")
    print("[OK] No upstream connection required")

    with GetsrvServer(
        (args.bind, PORT), GetsrvHandler
    ) as server:
        server.camera_id = camera_id
        server.template = template

        print(f"[LISTEN] {args.bind}:{PORT}")
        server.serve_forever()
