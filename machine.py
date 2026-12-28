"""One ARM guest. A UART byte hands ownership of shared RAM to the other side."""
import mmap
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile
import time

from display import SIZE, png

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = SIZE
RAM = 64 << 20
INPUT, FRAME = 0x1F00000, 0x2000000
KINDS = ("boot", "tap", "ink", "home", "back", "power", "next", "prev", "refresh", "tick")
SCENES = {b"H": "Home", b"L": "Library", b"R": "Reader", b"N": "Notebook", b"E": "Notebook",
          b"A": "Apps", b"P": "Settings", b"S": "Sleep", b"K": "KPM Store", b"X": "Custom"}
STORE = ROOT / "build/store-preview"


def pack_input(kind, points):
    if kind not in KINDS or not isinstance(points, list):
        raise ValueError("Invalid input")
    if kind == "ink":
        if not 1 <= len(points) <= 1024:
            raise ValueError("Invalid stroke length")
    elif len(points) != int(kind == "tap"):
        raise ValueError("Unexpected point count")
    clock = time.localtime()
    packet = bytearray(struct.pack("<5H", KINDS.index(kind), len(points),
                                  clock.tm_hour, clock.tm_min, STORE.is_file()))
    for point in points:
        if (not isinstance(point, list) or len(point) != 3 or
                any(type(v) is not int or not 0 <= v < limit
                    for v, limit in zip(point, (WIDTH, HEIGHT, 1025)))):
            raise ValueError("Invalid point")
        packet.extend(struct.pack("<3H", *point))
    return packet


def read_exact(process, size):
    deadline = time.monotonic() + 5
    data = bytearray()
    while len(data) < size:
        ready, _, _ = select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))
        if not ready:
            raise TimeoutError("No response from emulator process")
        chunk = os.read(process.stdout.fileno(), size - len(data))
        if not chunk:
            raise RuntimeError("Emulator process exited")
        data.extend(chunk)
    return bytes(data)


def stop(process):
    if not process:
        return
    process.stdin.close()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    process.stdout.close()


class Machine:
    def __init__(self, firmware):
        self.firmware = Path(firmware).resolve()
        self.temp = tempfile.TemporaryDirectory()
        self.ram = Path(self.temp.name) / "ram"
        with self.ram.open("w+b") as f:
            f.truncate(RAM)
            self.memory = mmap.mmap(f.fileno(), RAM)
        self.process = self.store = None
        self.scene = ""
        self.erasing = False

    def close_store(self):
        stop(self.store)
        self.store = None
        self.store_frame = None

    def close(self):
        self.close_store()
        self.stop_cpu()
        self.memory.close()
        self.temp.cleanup()

    def stop_cpu(self):
        if self.process:
            self.process.terminate()
            stop(self.process)
            self.process = None

    def boot(self):
        self.close_store()
        self.stop_cpu()
        self.scene = ""
        # The guest's save area survives a warm reboot of this session.
        self.process = subprocess.Popen([
            "qemu-system-arm", "-M", "virt,gic-version=2,memory-backend=ram",
            "-cpu", "cortex-a7", "-m", "64M",
            "-object", f"memory-backend-file,id=ram,mem-path={self.ram},size=64M,share=on",
            "-nodefaults", "-nic", "none", "-display", "none", "-serial", "stdio",
            "-kernel", str(self.firmware),
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        if read_exact(self.process, 1) != b"!":
            raise RuntimeError("Firmware did not identify itself")
        self.dispatch("boot", [])

    def store_event(self, kind, points):
        if not self.store:
            self.store = subprocess.Popen([STORE], stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, bufsize=0)
            command = "frame"
        elif kind == "tap":
            x, y, _ = points[0]
            command = f"tap {x} {y}"
        elif kind == "back":
            command = "back"
        else:
            return
        self.store.stdin.write((command + "\n").encode())
        status = read_exact(self.store, 5)
        if status == b"exit\n":
            self.dispatch("home", [])
        elif status == b"frame" and read_exact(self.store, 1) == b"\n":
            self.store_frame = read_exact(self.store, WIDTH * HEIGHT)
        else:
            raise RuntimeError("Invalid KPM preview response")

    def dispatch(self, kind, points):
        packet = pack_input(kind, points)
        if self.scene == "KPM Store" and kind in ("tap", "back"):
            self.store_event(kind, points)
            return
        self.memory[INPUT:INPUT + len(packet)] = packet
        self.process.stdin.write(b"!")
        reply = read_exact(self.process, 1)
        if reply not in SCENES:
            raise RuntimeError("Invalid firmware response")
        self.scene = SCENES[reply]
        self.erasing = reply == b"E"
        if self.scene == "KPM Store":
            self.store_event("frame", [])
        elif self.scene != "Sleep" and self.store:
            self.close_store()

    def pixels(self):
        if self.scene == "KPM Store":
            if self.store_frame is None:
                raise RuntimeError("Store preview is unavailable. Use Home to exit.")
            return self.store_frame
        if not self.scene or self.process.poll() is not None:
            raise RuntimeError("Firmware is offline. Restart the emulator after rebuilding.")
        return self.memory[FRAME:FRAME + WIDTH * HEIGHT]
