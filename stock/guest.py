"""Run the original Scribe userspace on a compatible Linux ARM virtual board."""
import os
from pathlib import Path
import subprocess
import tarfile
import re
import tempfile

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"


def entry(name, data, mode):
    fields = [1, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0]
    h = b"070701" + b"".join(b"%08x" % n for n in fields) + name + b"\0"
    return h + bytes(-len(h) % 4) + data + bytes(-len(data) % 4)


def font_entries():
    cache = WORK / "fonts.tar"
    if not cache.is_file():
        return b""
    files = []
    with tarfile.open(cache) as tar:
        for item in tar:
            if not (item.isfile() and re.fullmatch(r"[a-f0-9]{32}-le32d8[.]cache-3", item.name)):
                raise ValueError("Unexpected font index file")
            files.append(entry(item.name.encode(), tar.extractfile(item).read(), 0o100644))
    return b"".join(files)


def initramfs(inbox=None, *, profile=False):
    base = (WORK / "display.cpio.gz").read_bytes()
    files = [base, bytes(-len(base) % 4),
             entry(b"init", (HERE / "runtime/init").read_bytes(), 0o100755),
             font_entries()]
    if profile:
        files.append(entry(b"reader.lua", (HERE / "runtime/reader.lua").read_bytes(), 0o100644))
        files.append(entry(b"catalog.sql", (HERE / "runtime/catalog.sql").read_bytes(), 0o100644))
    if inbox is not None:
        files.append(entry(b"inbox", b"", 0o40700))
        for name, contents in inbox.items():
            if not name or name.startswith(".") or any(c in name for c in "/\\\0"):
                raise ValueError("Invalid inbox filename")
            files.append(entry(b"inbox/" + name.encode("utf-8"), contents, 0o100600))
    files.append(entry(b"TRAILER!!!", b"", 0))
    return b"".join(files)


def command(archive, console=False, data=False, new_data=False, *, profile=False, panel="screen.sock"):
    if profile and not data:
        raise ValueError("Offline profiles require a dedicated user disk")
    if new_data and not data:
        raise ValueError("Initial setup requires a user disk")
    boot = "console=ttyAMA0 rdinit=/init panic=2 loglevel=4"
    if console:
        boot += " lab.console=1"
    disks = []
    if data:
        boot += " lab.data=1"
        if new_data:
            boot += " lab.newdata=1"
        # virtio-mmio can enumerate drives in reverse order. Init checks the serial.
        disk = "profile/userstore.img" if profile else "userstore.img"
        serial = "SCRIBEPROFILE" if profile else "SCRIBEDATA"
        disks = ["-drive", f"if=none,file=../local/{disk},format=raw,id=user",
                 "-device", f"virtio-blk-device,drive=user,serial={serial}"]
    return ["qemu-system-arm", "-M", "virt,gic-version=2", "-cpu", "cortex-a15",
            # Keep two translation threads and reserve room for the stock
            # Java framework, KPP and the reader to share the code cache.
            "-accel", "tcg,thread=multi,tb-size=256",
            "-smp", "2", "-m", "1280M", "-nodefaults", "-nic", "none",
            "-display", "none", "-monitor", "none", "-chardev", "stdio,id=term,signal=off", "-serial", "chardev:term", "-no-reboot",
            "-kernel", "kernel/identity/zImage", "-initrd", str(archive),
            "-append", boot, *disks,
            "-drive", "if=none,file=../originals/rootfs.img,format=raw,readonly=on,id=stock",
            "-device", "virtio-blk-device,drive=stock,serial=SCRIBESTOCK",
            "-object", "rng-random,filename=/dev/urandom,id=rng0",
            "-device", "virtio-rng-device,rng=rng0",
            "-device", "virtio-serial-device,id=com",
            "-chardev", f"socket,id=panel,path={panel},server=on,wait=off",
            "-device", "virtserialport,chardev=panel,name=scribe.panel,nr=1"]


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.NamedTemporaryFile(dir=WORK) as file:
        file.write(initramfs())
        file.flush()
        raise SystemExit(subprocess.call(command(file.name, True), cwd=WORK))
