"""Start the offline guest with its own local web viewer."""
import argparse
import contextlib
import fcntl
import os
import shutil
import signal
import subprocess
import tempfile
import webbrowser
from http.server import ThreadingHTTPServer

from . import baseline, guest, local, notebooks, viewer


@contextlib.contextmanager
def virtual_machine(*, profile=False):
    if not shutil.which("qemu-system-arm"):
        raise SystemExit("Install qemu-system-arm before launching the reader.")
    for path in ("display.cpio.gz", "fonts.tar", "kernel/identity/zImage"):
        if not (guest.WORK / path).is_file():
            raise SystemExit(f"Missing {path}. Run make stock-build first.")
    with (guest.WORK / "guest.lock").open("a") as lock, tempfile.NamedTemporaryFile(dir=guest.WORK) as ram:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another instance of the stock VM is running.") from None
        baseline.verify_baseline()
        baseline.verify_package()
        if profile and local.ROOT.is_symlink():
            raise SystemExit("The local storage directory cannot be a symbolic link.")
        store = local.UserStore(local.ROOT / "profile") if profile else local.UserStore()
        ram.write(guest.initramfs(store.inbox(), profile=profile))
        ram.flush()
        boot_log = guest.WORK / "home-boot.log"
        with boot_log.open("wb") as log:
            store.prepare_disk()
            vm = subprocess.Popen(guest.command(ram.name, data=True, new_data=store.new, profile=profile), cwd=guest.WORK,
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            try:
                yield vm
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    try:
                        vm.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        vm.kill()
                        vm.wait()
                store.acknowledge(boot_log)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--profile", action="store_true", help="Run native Home and Notebooks on the offline profile disk")
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with ThreadingHTTPServer(("127.0.0.1", args.port), viewer.Handler) as http, virtual_machine(profile=args.profile) as vm:
        http.display = viewer.Display()
        http.profile = args.profile
        storage = local.ROOT / "profile" if args.profile else local.ROOT
        if not args.profile:
            http.notebooks = notebooks.Notebooks(storage)
        http.boot_log = guest.WORK / "home-boot.log"
        url = f"http://127.0.0.1:{http.server_port}/"
        print(f"Starting the stock userspace at {url}", flush=True)
        print(f"Add DRM-free TXT, PDF or MOBI files to {storage / 'books'} before the next start.", flush=True)
        print("Press Control-C to stop. The virtual user disk is kept.", flush=True)
        if args.open:
            webbrowser.open(url)
        http.timeout = 0.5
        try:
            while vm.poll() is None:
                http.handle_request()
            raise SystemExit("QEMU stopped. See stock/work/home-boot.log.")
        finally:
            http.display.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
