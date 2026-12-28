"""Grayscale display and loopback HTTP rules shared by both emulators."""
from http.server import BaseHTTPRequestHandler
import struct
import zlib

SIZE = (1860, 2480)


def png(pixels, width=SIZE[0]):
    """Encode the 8-bit panel or a strip of complete scanlines."""
    height = len(pixels) // width

    def chunk(tag, data):
        checksum = zlib.crc32(data, zlib.crc32(tag))
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    # Leave a zero filter byte before each row, without copying 2,480 slices.
    rows = memoryview(bytearray((width + 1) * height))
    source = memoryview(pixels)
    for y in range(height):
        i = y * (width + 1) + 1
        rows[i:i + width] = source[y * width:(y + 1) * width]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


class DisplayHandler(BaseHTTPRequestHandler):
    policy = "default-src 'self'; frame-ancestors 'none'"

    def local(self, *, require_origin=False):
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        port = self.server.server_port
        if hosts not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            return False
        return origins == ["http://" + hosts[0]] or (not origins and not require_origin)

    def send(self, code, body=b"", mime="text/plain", **headers):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        if code != 204:
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", self.policy)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers.items():
            if value is not None:
                self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass
