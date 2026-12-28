"""Time-limited boot of the original Scribe kernel on QEMU virt, separate from the UI demo."""
from pathlib import Path
import re
import subprocess
import tempfile

from .baseline import HERE, ORIGINALS, verify_baseline


def printk_lines(ram):
    # The Scribe's early serial port is absent on virt. Keep only the early
    # printk messages from our fresh offline VM. Never save a guest RAM dump.
    with ram.open("rb") as memory:
        data = memory.read(32 << 20)
    start = data.find(b"Booting Linux on physical CPU 0x0")
    if start < 0:
        return []
    records = re.findall(rb"-\(\d+\)\[[^\x00\n]{1,60}?\]([ -~]{3,})", data[start:start+65536])
    lines = []
    for record in records:
        line = record.decode("ascii")
        lines.append(line)
        if "System halted" in line:
            break
    return lines


def boot():
    verify_baseline()
    with tempfile.TemporaryDirectory() as temp:
        ram = Path(temp) / "ram"
        command = [
            "qemu-system-aarch64", "-machine", "virt,gic-version=3,memory-backend=ram",
            "-cpu", "cortex-a53,aarch64=off", "-smp", "2", "-m", "1024",
            "-object", f"memory-backend-file,id=ram,mem-path={ram},size=1G,share=on",
            "-nodefaults", "-nic", "none", "-display", "none", "-serial", "none",
            "-no-reboot", "-kernel", "boot/zImage", "-initrd", "boot/ramdisk",
            "-dtb", "boot/barolo.dtb",
            "-drive", "if=none,file=rootfs.img,format=raw,readonly=on,id=stock",
            "-device", "virtio-blk-device,drive=stock",
        ]
        with subprocess.Popen(command, cwd=ORIGINALS, stdin=subprocess.DEVNULL) as guest:
            try:
                guest.wait(timeout=6)
            except subprocess.TimeoutExpired:
                guest.terminate()
                try:
                    guest.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    guest.kill()
                    guest.wait()
        lines = printk_lines(ram) if ram.is_file() else []
    directory = HERE / "work"
    directory.mkdir(exist_ok=True)
    log = directory / "stock-boot.log"
    log.write_text("".join(line + "\n" for line in lines))
    for line in lines:
        if line.startswith(("Linux version", "OF: fdt:Machine model", "earlycon:", "Falcon BIOS",
                            "Unhandled fault", "Kernel panic", "Reboot failed")):
            print(line)
    print(f"Early kernel log saved to {log}")
    if any("System halted" in line or "Kernel panic" in line for line in lines):
        raise SystemExit("Stock boot halted before a working display. No fallback image started.")
    raise SystemExit("The diagnostic ended without confirming a stock boot.")


if __name__ == "__main__":
    boot()
