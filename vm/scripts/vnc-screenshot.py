#!/usr/bin/env python3
"""Save a PNG screenshot of a VNC server (e.g. the VM console Packer exposes during a build).

Minimal RFB 3.3/3.8 client, standard library only, no-auth servers only.

Usage: vnc-screenshot.py <port> <output.png> [host]
"""

import socket
import struct
import sys
import zlib


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("VNC server closed the connection")
        buf += chunk
    return bytes(buf)


def handshake(sock: socket.socket) -> tuple[int, int]:
    version = recv_exact(sock, 12)
    minor = int(version[8:11])
    sock.sendall(b"RFB 003.008\n" if minor >= 8 else b"RFB 003.003\n")
    if minor >= 7:
        (count,) = struct.unpack("B", recv_exact(sock, 1))
        types = recv_exact(sock, count)
        if 1 not in types:
            raise ConnectionError(f"server requires authentication (types {list(types)})")
        sock.sendall(b"\x01")
        (result,) = struct.unpack(">I", recv_exact(sock, 4))
        if result != 0:
            raise ConnectionError("VNC security handshake failed")
    else:
        (sec,) = struct.unpack(">I", recv_exact(sock, 4))
        if sec != 1:
            raise ConnectionError(f"server requires authentication (type {sec})")
    sock.sendall(b"\x01")  # ClientInit: shared session, do not disconnect other clients
    width, height = struct.unpack(">HH", recv_exact(sock, 4))
    recv_exact(sock, 16)  # server pixel format, replaced below
    (name_len,) = struct.unpack(">I", recv_exact(sock, 4))
    recv_exact(sock, name_len)
    return width, height


def capture(port: int, host: str = "127.0.0.1") -> tuple[int, int, bytes]:
    with socket.create_connection((host, port), timeout=15) as sock:
        width, height = handshake(sock)
        # 32 bpp true colour, little endian, red/green/blue shifts 16/8/0 -> bytes B,G,R,X
        sock.sendall(struct.pack(">B3xBBBBHHHBBB3x", 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
        sock.sendall(struct.pack(">BxHi", 2, 1, 0))  # raw encoding only
        sock.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, width, height))
        fb = bytearray(width * height * 4)
        while True:
            (msg,) = struct.unpack("B", recv_exact(sock, 1))
            if msg == 0:  # FramebufferUpdate
                recv_exact(sock, 1)
                (rects,) = struct.unpack(">H", recv_exact(sock, 2))
                for _ in range(rects):
                    x, y, w, h, enc = struct.unpack(">HHHHi", recv_exact(sock, 12))
                    if enc != 0:
                        raise ConnectionError(f"unexpected encoding {enc}")
                    data = recv_exact(sock, w * h * 4)
                    for row in range(h):
                        start = ((y + row) * width + x) * 4
                        fb[start:start + w * 4] = data[row * w * 4:(row + 1) * w * 4]
                return width, height, bytes(fb)
            if msg == 2:  # Bell
                continue
            if msg == 3:  # ServerCutText
                recv_exact(sock, 3)
                (length,) = struct.unpack(">I", recv_exact(sock, 4))
                recv_exact(sock, length)
                continue
            raise ConnectionError(f"unexpected server message {msg}")


def write_png(path: str, width: int, height: int, bgrx: bytes) -> None:
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        line = bgrx[y * width * 4:(y + 1) * width * 4]
        for i in range(0, len(line), 4):
            rows += bytes((line[i + 2], line[i + 1], line[i]))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(rows), 6)))
        f.write(chunk(b"IEND", b""))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    w, h, pixels = capture(int(sys.argv[1]), sys.argv[3] if len(sys.argv) > 3 else "127.0.0.1")
    write_png(sys.argv[2], w, h, pixels)
    print(f"{sys.argv[2]}: {w}x{h}")
