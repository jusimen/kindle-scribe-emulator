#!/bin/sh
# The build context contains no Kindle files. All outputs stay in stock/work.
set -eu
cd "$(dirname "$0")"
out=../work/kernel/identity
mkdir -p "$out"
docker build --output "type=local,dest=$out" .
python3 - "$out" <<'PY'
from pathlib import Path
import subprocess
import sys

out = Path(sys.argv[1])
command = [
    "qemu-system-arm", "-machine", "virt,gic-version=2", "-cpu", "cortex-a15",
    "-m", "256M", "-nodefaults", "-nic", "none", "-display", "none",
    "-serial", "stdio", "-no-reboot", "-kernel", str(out/"zImage"),
    "-initrd", str(out/"probe.cpio.gz"), "-append", "console=ttyAMA0 rdinit=/init panic=1"
]
probe = subprocess.run(command, timeout=30, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
(out/"probe.log").write_bytes(probe.stdout)
if (probe.returncode or b"Binder v7 write/read probe passed" not in probe.stdout
        or b"32-bit time compatibility probe passed" not in probe.stdout
        or b"Synthetic read-only usid probe passed" not in probe.stdout
        or b"/dev/uinput to evdev pressure probe passed" not in probe.stdout
        or b"Synthetic board probe passed" not in probe.stdout):
    raise SystemExit("Probe failed. See stock/work/kernel/identity/probe.log")
print("ARM kernel booted. Binder v7, legacy time, synthetic board and uinput probes passed.")
PY
