"""Authenticated LAN transport for the tested Victure PC530 protocol."""
import ctypes as C
import hmac
import ipaddress
import math
import os
import secrets
import socket
import struct
import time
from pathlib import Path

from victure_rpc import encode_protobuf, parse_protobuf, build_rpc
from victure_crypto import decrypt_rpc


def fields(data):
    return {t: v for t, w, v in parse_protobuf(data)}


def unpack_rpc(data):
    if len(data) < 4 or struct.unpack_from('>I', data)[0] != len(data):
        raise ValueError('Invalid RPC length')
    return fields(data[4:])


def wrap_rpc(header):
    return struct.pack('>I', len(header) + 4) + header


def discover(camera_ip, local_ip, uuid, discovery_port):
    body = encode_protobuf([(1, 2, b'')])
    packet = wrap_rpc(encode_protobuf([
        (1, 0, 23), (3, 2, b'4.0.0'), (4, 2, b'Search'),
        (5, 0, secrets.randbelow(65535)), (8, 0, 0), (9, 0, 1),
        (11, 2, body), (14, 0, 0),
    ]))
    sent = received = from_camera = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((local_ip, 0))
        sock.settimeout(0.5)
        deadline = time.monotonic() + 5
        next_send = 0
        while time.monotonic() < deadline:
            if time.monotonic() >= next_send:
                sock.sendto(packet, (camera_ip, discovery_port))
                sent += 1
                next_send = time.monotonic() + 1
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            received += 1
            if addr[0] != camera_ip:
                continue
            from_camera += 1
            try:
                outer = unpack_rpc(data)
                if outer.get(4) != b'Search' or outer.get(8) != 0:
                    continue
                inner = fields(outer.get(11, b''))
                if inner.get(1) != uuid or inner.get(2) != camera_ip.encode():
                    continue
                port = inner.get(3)
                if isinstance(port, int) and 1 <= port <= 65535:
                    print(f'LAN discovery verified: {camera_ip}:{port}')
                    return port
            except (ValueError, KeyError, TypeError, IndexError):
                continue
    raise ConnectionError(
        f'LAN discovery timed out (sent={sent}, received={received}, '
        f'from_camera={from_camera})'
    )


def handshake(camera_ip, local_ip, camera_port, uuid, secret):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((local_ip, 0))
        sock.settimeout(0.25)
        local_port = sock.getsockname()[1]
        info = encode_protobuf([
            (1, 2, b''), (2, 2, local_ip.encode()),
            (4, 0, local_port), (5, 2, secret),
        ])
        request = build_rpc(b'LocalTrans', secrets.randbelow(65535), [
            (1, 2, uuid), (3, 2, info),
        ])
        sock.sendto(request, (camera_ip, camera_port))
        peer = None
        peer_sequence = None
        verified = False
        replied = False
        deadline = time.monotonic() + 12

        def send_three(packet, addr):
            for _ in range(3):
                sock.sendto(packet, addr)
                time.sleep(0.001)

        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            if addr[0] != camera_ip or (peer is not None and addr != peer):
                continue
            try:
                outer = unpack_rpc(data)
                method = outer.get(4)
                if method not in (b'LocalTrans', b'P2pConn'):
                    continue
                if outer.get(8) != 1 or outer.get(6, 0) != 0:
                    continue
                inner = fields(decrypt_rpc(method, outer[5], outer[11]))
                kind = outer.get(9)
                if method == b'LocalTrans' and kind == 2:
                    if inner.get(1) != uuid:
                        continue
                    info = fields(inner.get(3, b''))
                    if info.get(2) != camera_ip.encode() or info.get(4) != addr[1]:
                        continue
                    if peer is None:
                        peer = addr
                        peer_sequence = secrets.randbelow(65535)
                        send_three(build_rpc(b'P2pConn', peer_sequence,
                                              [(1, 2, secret)]), peer)
                elif method == b'P2pConn' and peer == addr:
                    if kind == 1:
                        key = inner.get(1, b'')
                        if not isinstance(key, bytes) or not hmac.compare_digest(key, secret):
                            continue
                        verified = True
                        response = build_rpc(b'P2pConn', outer[5], [])
                        header = encode_protobuf([
                            (t, w, 2 if t == 9 else v)
                            for t, w, v in parse_protobuf(response[4:])
                        ])
                        send_three(wrap_rpc(header), peer)
                    elif kind == 2 and outer.get(5) == peer_sequence:
                        replied = True
                if peer and verified and replied:
                    print('LAN P2P handshake complete')
                    return local_port, peer
            except (ValueError, KeyError, TypeError, IndexError):
                continue
    raise ConnectionError('LAN P2P handshake timed out')


def load_native():
    lib = C.CDLL(str(Path(__file__).resolve().with_name('libvicture_enet.so')))
    lib.vl_open.argtypes = [C.c_char_p, C.c_uint16, C.c_char_p, C.c_uint16, C.c_uint32]
    lib.vl_open.restype = C.c_void_p
    lib.vl_send.argtypes = [C.c_void_p, C.c_void_p, C.c_size_t]
    lib.vl_send.restype = C.c_int
    lib.vl_recv.argtypes = [C.c_void_p, C.c_void_p, C.c_size_t, C.c_uint32]
    lib.vl_recv.restype = C.c_int
    lib.vl_close.argtypes = [C.c_void_p]
    lib.vl_close.restype = None
    return lib


class ENetSocket:
    def __init__(self, local_ip, local_port, peer):
        self.lib = load_native()
        self.handle = self.lib.vl_open(local_ip.encode(), local_port,
                                       peer[0].encode(), peer[1], 10000)
        if not self.handle:
            raise ConnectionError('ENet connect failed')
        self.timeout = 15
        self.pending = b''
        self.buffer = C.create_string_buffer(1024 * 1024)
        print(f'LAN ENet connected: {peer[0]}:{peer[1]}')

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        if not self.handle:
            raise ConnectionError('ENet socket closed')
        if not data:
            return
        buf = C.create_string_buffer(data, len(data))
        if self.lib.vl_send(self.handle, buf, len(data)) != 0:
            raise ConnectionError('ENet send failed')

    def recv(self, size):
        if not self.handle:
            raise ConnectionError('ENet socket closed')
        if size <= 0:
            return b''
        if not self.pending:
            timeout = 15000 if self.timeout is None else max(0, math.ceil(self.timeout * 1000))
            n = self.lib.vl_recv(self.handle, self.buffer, len(self.buffer), timeout)
            if n == 0:
                raise socket.timeout('ENet receive timeout')
            if n < 0:
                reason = {
                    -1: 'ENet peer disconnected',
                    -2: 'ENet packet exceeds receive buffer',
                    -3: 'ENet host service failed',
                    -4: 'ENet receive called without a connected peer',
                }.get(n, f'ENet receive failed ({n})')
                raise ConnectionError(reason)
            self.pending = self.buffer.raw[:n] if n == len(self.buffer) else C.string_at(self.buffer, n)
        result, self.pending = self.pending[:size], self.pending[size:]
        return result

    def close(self):
        if self.handle:
            handle, self.handle = self.handle, None
            self.lib.vl_close(handle)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def open_local(config):
    camera_ip = str(ipaddress.IPv4Address(os.environ['VICTURE_CAMERA_IP']))
    local_ip = str(ipaddress.IPv4Address(os.environ['VICTURE_LOCAL_IP']))
    discovery_port = int(os.environ.get('VICTURE_DISCOVERY_PORT', '32345'))
    if not 1 <= discovery_port <= 65535:
        raise ValueError('Invalid discovery port')
    uuid, secret = config['uuid'].encode(), config['secret'].encode()
    if not uuid or not secret:
        raise ValueError('Missing local credentials')
    camera_port = discover(camera_ip, local_ip, uuid, discovery_port)
    local_port, peer = handshake(camera_ip, local_ip, camera_port, uuid, secret)
    # The tested handoff closes the handshake socket and rebinds the same port.
    return ENetSocket(local_ip, local_port, peer)
