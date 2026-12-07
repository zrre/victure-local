import struct


def read_varint(data, pos):
    value = 0

    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise ValueError("Truncated varint")

        byte = data[pos]
        pos += 1
        value |= (byte & 0x7f) << shift

        if not byte & 0x80:
            return value, pos

    raise ValueError("Invalid varint")


def parse_protobuf(data):
    pos = 0
    fields = []

    while pos < len(data):
        key, pos = read_varint(data, pos)

        field = key >> 3
        wire = key & 7

        if field == 0:
            raise ValueError("Invalid field number")

        if wire == 0:
            value, pos = read_varint(data, pos)

        elif wire == 2:
            size, pos = read_varint(data, pos)

            if pos + size > len(data):
                raise ValueError("Truncated field")

            value = data[pos:pos + size]
            pos += size

        elif wire in (1, 5):
            size = 8 if wire == 1 else 4

            if pos + size > len(data):
                raise ValueError("Truncated fixed field")

            value = data[pos:pos + size]
            pos += size

        else:
            raise ValueError(f"Unknown wire type {wire}")

        fields.append((field, wire, value))

    return fields


def encode_varint(value):
    if value < 0:
        raise ValueError("Negative varint")

    result = bytearray()

    while value > 0x7f:
        result.append((value & 0x7f) | 0x80)
        value >>= 7

    result.append(value)
    return bytes(result)


def encode_protobuf(fields):
    result = bytearray()

    for tag, wire, value in fields:
        result.extend(
            encode_varint((tag << 3) | wire)
        )

        if wire == 0:
            result.extend(encode_varint(value))

        elif wire == 2:
            result.extend(encode_varint(len(value)))
            result.extend(value)

        elif wire in (1, 5):
            result.extend(value)

        else:
            raise ValueError(f"Unsupported wire: {wire}")

    return bytes(result)


def as_dict(fields):
    return {tag: value for tag, wire, value in fields}


def wrap_rpc(body):
    return struct.pack(">I", len(body) + 4) + body


def pack_rpc(fields):
    return wrap_rpc(encode_protobuf(fields))


def unpack_rpc_fields(raw):
    if len(raw) < 4:
        raise ValueError("Incomplete RPC frame")

    if struct.unpack_from(">I", raw)[0] != len(raw):
        raise ValueError("Invalid RPC frame length")

    return parse_protobuf(raw[4:])


def unpack_rpc(raw):
    return as_dict(unpack_rpc_fields(raw))


def build_rpc(method, sequence, fields):
    from victure_crypto import encrypt_rpc

    plaintext = encode_protobuf(fields)

    encrypted = encrypt_rpc(
        method, sequence, plaintext
    )

    body = encode_protobuf([
        (1, 0, 23),
        (3, 2, b"4.0.0"),
        (4, 2, method),
        (5, 0, sequence),
        (8, 0, 1),
        (9, 0, 1),
        (11, 2, encrypted),
        (14, 0, 0),
    ])

    return wrap_rpc(body)
