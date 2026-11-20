"""Klien WebSocket minimal RFC 6455 (stdlib: socket, ssl, hashlib). Hanya yang dibutuhkan: handshake klien,
frame teks (masked), ping/pong, close, fragmentasi. Tanpa ekstensi/kompresi.
Spesifikasi: https://datatracker.ietf.org/doc/html/rfc6455
"""
import base64
import hashlib
import os
import socket
import ssl
import struct
from urllib.parse import urlparse

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_MSG = 8 * 1024 * 1024


class WebSocketClient:
    def __init__(self, url, timeout=10):
        self.url, self.timeout = url, timeout
        self.sock = None
        self.buf = b""

    def connect(self):
        u = urlparse(self.url)
        if u.scheme not in ("ws", "wss"):
            raise ValueError("URL harus ws:// atau wss://")
        port = u.port or (443 if u.scheme == "wss" else 80)
        raw = socket.create_connection((u.hostname, port), timeout=self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if u.scheme == "wss" else raw
        key = base64.b64encode(os.urandom(16))
        path = (u.path or "/") + (("?" + u.query) if u.query else "")
        host = u.hostname + (f":{u.port}" if u.port else "")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key.decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("koneksi ditutup saat handshake")
            head += chunk
            if len(head) > 65536:
                raise ConnectionError("header handshake terlalu besar")
        head, self.buf = head.split(b"\r\n\r\n", 1)
        lines = head.decode("latin1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise ConnectionError(f"handshake ditolak: {lines[0]}")
        hdrs = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
        want = base64.b64encode(hashlib.sha1(key + GUID).digest()).decode()
        if hdrs.get("sec-websocket-accept") != want:
            raise ConnectionError("Sec-WebSocket-Accept tidak cocok")

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("koneksi ditutup server")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, opcode, payload=b""):
        n = len(payload)
        hdr = bytes([0x80 | opcode])
        hdr += bytes([0x80 | n]) if n < 126 else (bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", n))
        mask = os.urandom(4)
        self.sock.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send_text(self, s):
        self._send_frame(0x1, s.encode())

    def recv(self, timeout=None):
        """Satu pesan teks utuh, atau None bila timeout. ConnectionError bila ditutup."""
        self.sock.settimeout(timeout if timeout is not None else self.timeout)
        msg, opcode_first = b"", None
        while True:
            try:
                b1, b2 = self._read(2)
            except (socket.timeout, TimeoutError):
                if self.buf:  # frame setengah jalan: jangan membuang data
                    raise
                return None
            fin, op = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            if n > MAX_MSG:
                raise ConnectionError("frame terlalu besar")
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n) if n else b""
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x9:
                self._send_frame(0xA, data)
            elif op == 0xA:
                pass
            elif op == 0x8:
                try:
                    self._send_frame(0x8, data[:2])
                except OSError:
                    pass
                raise ConnectionError("server menutup koneksi")
            else:
                if op in (0x1, 0x2):
                    opcode_first = op
                msg += data
                if len(msg) > MAX_MSG:
                    raise ConnectionError("pesan terlalu besar")
                if fin:
                    return msg.decode("utf-8", "replace") if opcode_first == 0x1 else msg.decode("latin1")

    def close(self):
        try:
            if self.sock:
                try:
                    self._send_frame(0x8, struct.pack(">H", 1000))
                except OSError:
                    pass
                self.sock.close()
        finally:
            self.sock = None
