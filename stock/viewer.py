#!/usr/bin/env python3
"""Loopback viewer for the offline KPP display inside the QEMU guest."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
import struct
import threading
import time
import zlib

SIZE = (1860, 2480)

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
FILES = {
    "/": (HERE / "viewer/index.html", "text/html"),
    "/viewer.css": (HERE / "viewer/viewer.css", "text/css"),
    "/viewer.js": (HERE / "viewer/viewer.js", "text/javascript"),
    "/notebooks.js": (HERE / "viewer/notebooks.js", "text/javascript"),
    "/style.css": (WEB / "style.css", "text/css"),
    "/mark.svg": (WEB / "mark.svg", "image/svg+xml"),
}
SOCKET = HERE / "work/screen.sock"
OPEN_NOTEBOOKS = object()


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


class Snapshot:
    """Keep the full pixels as the base for the next incremental guest reply."""
    def __init__(self, pixels, changed_rows=None):
        self.etag = '"' + secrets.token_hex(16) + '"'
        self.pixels = pixels
        self.changed_rows = changed_rows
        self.encoded = None
        self.lock = threading.Lock()

    def image(self):
        # A tab encoding this image must not block input or a later capture.
        with self.lock:
            if self.encoded is None:
                self.encoded = png(self.pixels, SIZE[0])
            return self.encoded


class Display:
    """Keep one virtio-serial channel open and serialize requests across tabs."""
    def __init__(self, panel=SOCKET):
        self.panel = panel
        self.lock = threading.Lock()
        self.channel = None
        self.latest = None

    def close(self):
        with self.lock:
            self._close()

    def _close(self):
        self.latest = None
        if self.channel is not None:
            self.channel.close()
            self.channel = None

    def _synchronize(self):
        # A previous connection may have timed out mid-frame during boot.
        # Wait for our own marker before sending any command, especially input.
        marker = b"sync " + secrets.token_hex(16).encode("ascii")
        self.channel.sendall(marker + b"\n")
        deadline = time.monotonic() + 8
        tail = b""
        while time.monotonic() < deadline:
            data = self.channel.recv(65536)
            if not data:
                break
            tail = (tail + data)[-len(marker):]
            if tail == marker:
                return
        raise OSError("No response from the display bridge")

    def frame(self, etag, allow_rows=False):
        # The guest tracks changes since its last capture, not per browser tab.
        # Only the tab holding our latest snapshot can skip drawing it.
        with self.lock:
            has_base = self.latest is not None and etag == self.latest.etag
            kind = "poll" if etag else "frame"
            result = self._request(kind)
            if result is None:
                return None
            current = self.latest
        if has_base and result is False:
            return current.etag, None, None
        # Only the tab that just advanced from the exact previous snapshot
        # can apply this strip. Other tabs catch up with the full image.
        if allow_rows and has_base and current.changed_rows:
            start, count = current.changed_rows
            width = SIZE[0]
            strip = memoryview(current.pixels)[start * width:(start + count) * width]
            return current.etag, png(strip, width), start
        return current.etag, current.image(), None

    def request(self, *args):
        """Return pixels, True or OPEN_NOTEBOOKS for input, False if unchanged, None if unavailable."""
        with self.lock:
            return self._request(*args)

    def _read_into(self, remaining):
        while remaining:
            n = self.channel.recv_into(remaining)
            if not n:
                raise OSError("Incomplete display frame")
            remaining = remaining[n:]

    def _request(self, *args):
        try:
            if self.channel is None:
                self.channel = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.channel.settimeout(8)
                self.channel.connect(str(self.panel))
                self._synchronize()
            if args[0] == "poll" and self.latest is None:
                args = ("frame",)
            self.channel.sendall((" ".join(args) + "\n").encode("ascii"))
            reply = self.channel.recv(1)
            if reply == b"-":
                self.latest = None
                return None  # The guest is reachable, no mapped KPP window.
            if args[0] == "poll" and reply == b"=":
                return False
            if args[0] in ("tap", "release") and reply == b"N":
                return OPEN_NOTEBOOKS
            capture = args[0] in ("frame", "poll")
            if not capture and reply == b"+":
                return True
            width, height = SIZE
            changed_rows = None
            if capture and reply == b"F":
                pixels = bytearray(width * height)
                self._read_into(memoryview(pixels))
            elif args[0] == "poll" and reply == b"R":
                header = memoryview(bytearray(4))
                self._read_into(header)
                start, count = struct.unpack(">HH", header)
                if not count or start + count > height:
                    raise OSError("Invalid display rows")
                changed_rows = (start, count)
                # Another tab may still be encoding the previous snapshot.
                pixels = self.latest.pixels.copy()
                self._read_into(memoryview(pixels)[start * width:(start + count) * width])
            else:
                raise OSError("Invalid display response")
            # WetInk can return the same pixels while draining the pen FIFO.
            if args[0] == "poll" and pixels == self.latest.pixels:
                return False
            self.latest = Snapshot(pixels, changed_rows)
            return pixels
        except OSError:
            # Reconnect on the next request, never replay a gesture.
            self._close()
            raise


def gesture(body):
    event = json.loads(body)
    if not isinstance(event, dict):
        raise ValueError()
    kind, points = event.get("kind"), event.get("points")
    if kind == "back" and points == []:
        return ["back"]
    if not isinstance(points, list) or len(points) % 2:
        raise ValueError()
    count = len(points) // 2
    command = [kind]
    if kind in ("press", "pen", "move", "release", "cancel"):
        stroke = event.get("id")
        if type(stroke) is not int or not 1 <= stroke <= 0x7fffffff:
            raise ValueError()
        command.append(str(stroke))
    elif kind not in ("tap", "drag"):
        raise ValueError()
    if kind == "move":
        if not 1 <= count <= 32:
            raise ValueError()
    elif count != {"cancel": 0, "drag": 2}.get(kind, 1):
        raise ValueError()
    if any(type(n) is not int or not 0 <= n < limit for n, limit in zip(points, SIZE * count)):
        raise ValueError()
    return [*command, *map(str, points)]


def ready(data, profile):
    if profile:
        return b"Offline notebook catalog ready" in data and b"Mapped APPID:KPP-HOME" in data
    return b"Mapped APPID:KPP-LIBRARY" in data


def stage(log, profile=False):
    # Return only fixed descriptions. Guest logs never cross the HTTP boundary.
    with log.open("rb") as file:
        data = file.read(32768)
    if b"Boot stopped:" in data:
        return b"Startup stopped. See the local boot log."
    if ready(data, profile):
        return b"Waiting for the display"
    for marker, message in (
        (b"Timeout waiting", b"Java startup timed out"),
        (b"KPP service ready", b"Opening offline Home" if profile else b"Opening your offline Library"),
        (b"Launching home (", b"Loading the Home application"),
        (b"Launching framework (", b"Starting the Kindle framework"),
        (b"Device profile ", b"Starting Kindle services"),
    ):
        if marker in data:
            return message
    return b"Booting the virtual Scribe"


class Handler(BaseHTTPRequestHandler):
    def local(self):
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        port = self.server.server_port
        if hosts not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            return False
        return origins == ["http://" + hosts[0]] or (not origins and self.command == "GET")

    def send(self, code, body=b"", mime="text/plain", *, etag=None, row=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        if code != 204:
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        if etag is not None:
            self.send_header("ETag", etag)
        if row is not None:
            self.send_header("X-Frame-Row", str(row))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass

    def do_GET(self):
        if not self.local():
            return self.send(403)
        profile = getattr(self.server, "profile", False)
        if self.path in FILES:
            path, mime = FILES[self.path]
            body = path.read_bytes()
            if self.path == "/" and profile:
                body = body.replace(b'data-mode="library"', b'data-mode="profile"')
                body = body.replace(b"<span>Offline</span>", b"<span>Offline Reader</span>")
            return self.send(200, body, mime)
        log = getattr(self.server, "boot_log", None)
        if self.path == "/stage" and log:
            return self.send(200, stage(log, profile))
        if self.path == "/notebooks" and hasattr(self.server, "notebooks"):
            try:
                data = self.server.notebooks.list()
            except OSError:
                return self.send(503, b"Cannot read the local notebook list.")
            return self.send(200, json.dumps(data).encode(), "application/json")
        if self.path != "/frame":
            return self.send(404)
        if log:
            with log.open("rb") as boot:
                if not ready(boot.read(32768), profile):
                    return self.send(503, b"Opening offline Home" if profile else b"Opening your offline Library")
        try:
            frame = self.server.display.frame(self.headers.get("If-None-Match"),
                                              self.headers.get("X-Frame-Rows") == "1")
        except OSError:
            return self.send(503, b"Display unavailable")
        if frame is None:
            return self.send(503, b"No KPP window available")
        tag, image, row = frame
        if image is None:
            return self.send(204, etag=tag)
        self.send(200, image, "image/png", etag=tag, row=row)

    def do_POST(self):
        if not self.local() or self.headers.get_content_type() != "application/json":
            return self.send(403)
        notebook = self.path == "/notebooks" and hasattr(self.server, "notebooks")
        if self.path != "/input" and not notebook:
            return self.send(404)
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 1 <= n <= 1024:
                raise ValueError()
            body = self.rfile.read(n)
            if notebook:
                payload = json.loads(body)
                try:
                    item = self.server.notebooks.launch(payload, self.server.display)
                except ValueError as exc:
                    return self.send(400, str(exc).encode())
                return self.send(202, json.dumps(item).encode(), "application/json")
            reply = self.server.display.request(*gesture(body))
            if reply is OPEN_NOTEBOOKS:
                # Only the tab that sent this gesture should open the launcher.
                return self.send(200, b'{"action":"notebooks"}', "application/json")
            if not reply:
                return self.send(503, b"Input unavailable")
        except (ValueError, RecursionError):
            return self.send(400, b"Invalid notebook request" if notebook else b"Invalid gesture")
        except OSError:
            if notebook:
                return self.send(503, b"Notebook unavailable. When Kindle Home is ready, reopen it from the list.")
            return self.send(503, b"Input unavailable")
        self.send(204)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.display = Display()
        print(f"Stock display viewer at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.display.close()
