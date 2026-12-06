import hashlib
import os
from pathlib import Path
from twofish import Twofish

suffix_path = Path(
    os.environ.get(
        "VICTURE_RPC_SUFFIX_FILE",
        "/app/private/rpc-suffix.bin"
    )
)

suffix = suffix_path.read_bytes()

if not suffix:
    raise ValueError("Empty RPC suffix")


def decrypt_rpc(method, sequence, ciphertext):
    if not ciphertext or len(ciphertext) % 16:
        raise ValueError("Invalid ciphertext length")

    material = (
        method
        + str(sequence).encode()
        + suffix
    )

    key = hashlib.md5(material).hexdigest().encode()

    cipher = Twofish(key)

    plaintext = b"".join(
        cipher.decrypt(ciphertext[i:i + 16])
        for i in range(0, len(ciphertext), 16)
    )

    padding = plaintext[-1]

    if not 1 <= padding <= 16:
        raise ValueError("Invalid padding length")

    if plaintext[-padding:] != bytes([padding]) * padding:
        raise ValueError("Invalid padding bytes")

    return plaintext[:-padding]


def encrypt_rpc(method, sequence, plaintext):
    material = (
        method
        + str(sequence).encode()
        + suffix
    )

    key = hashlib.md5(material).hexdigest().encode()
    cipher = Twofish(key)

    padding = 16 - len(plaintext) % 16
    data = plaintext + bytes([padding]) * padding

    return b"".join(
        cipher.encrypt(data[i:i + 16])
        for i in range(0, len(data), 16)
    )
