#!/usr/bin/env python3
"""Loopback HTTP frontend for a single virtual Scribe."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
import webbrowser

from display import DisplayHandler
from machine import KINDS, Machine, ROOT, png

FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "text/javascript"), "/mark.svg": ("mark.svg", "image/svg+xml")}


class Handler(DisplayHandler):
    policy = "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'"

    def do_GET(self):
        if not self.local():
            return self.send(403, b"Local access only")
        if self.path not in FILES:
            return self.send(404, b"Unknown resource")
        name, mime = FILES[self.path]
        self.send(200, (ROOT / "web" / name).read_bytes(), mime)

    def do_POST(self):
        if not self.local() or self.headers.get_content_type() != "application/json":
            return self.send(403, b"Local JSON input only")
        if self.path != "/event":
            return self.send(404, b"Unknown resource")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 32768:
                raise ValueError()
            event = json.loads(self.rfile.read(size))
            if not isinstance(event, dict):
                raise ValueError()
            kind = event.get("kind")
            if kind not in (*KINDS[1:], "restart", "frame"):
                raise ValueError()
            with self.server.lock:
                guest = self.server.guest
                start = time.monotonic()
                if kind == "restart":
                    guest.boot()
                elif kind != "frame":
                    guest.dispatch(kind, event.get("points", []))
                elapsed = (time.monotonic() - start) * 1000
                scene, pixels, erasing = guest.scene, guest.pixels(), guest.erasing
        except (ValueError, RecursionError):
            return self.send(400, b"Invalid input event")
        except (RuntimeError, OSError) as exc:
            return self.send(503, str(exc).encode())
        self.send(200, png(pixels), "image/png", **{"X-Scene": scene, "X-Render-ms": round(elapsed, 1),
                                                    "X-Eraser": int(erasing)})


def serve():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--firmware", type=Path, default=ROOT / "build/scribe.elf")
    parser.add_argument("--open", action="store_true", help="open the display in the default browser")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.guest = Machine(args.firmware)
        server.lock = threading.Lock()
        try:
            server.guest.boot()
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"Scribe emulator ready at {url}", flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with server.lock:
                server.guest.close()


if __name__ == "__main__":
    serve()
