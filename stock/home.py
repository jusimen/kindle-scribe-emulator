"""Start the offline guest with its own local web viewer."""
import argparse
import contextlib
import errno
import fcntl
import os
import shutil
import signal
import subprocess
import tempfile
import webbrowser
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import baseline, guest, local, notebooks, viewer


@contextlib.contextmanager
def virtual_machine(*, profile=False):
    if not shutil.which("qemu-system-arm"):
        raise SystemExit("Install qemu-system-arm before launching the reader.")
    for path in ("display.cpio.gz", "fonts.tar", "kernel/identity/zImage"):
        if not (guest.WORK / path).is_file():
            raise SystemExit(f"Missing {path}. Run make stock-build first.")
    # A short local socket path also works in deep checkouts and on WSL mounts.
    with (guest.WORK / "guest.lock").open("a") as lock, tempfile.TemporaryDirectory(dir="/tmp") as scratch:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another instance of the stock VM is running.") from None
        baseline.verify_baseline()
        baseline.verify_package()
        if profile and local.ROOT.is_symlink():
            raise SystemExit("The local storage directory cannot be a symbolic link.")
        store = local.UserStore(local.ROOT / "profile") if profile else local.UserStore()
        ram = Path(scratch) / "boot.cpio"
        panel = Path(scratch) / "screen.sock"
        ram.write_bytes(guest.initramfs(store.inbox(), profile=profile))
        boot_log = guest.WORK / "home-boot.log"
        with boot_log.open("wb") as log:
            store.prepare_disk()
            vm = subprocess.Popen(guest.command(ram, data=True, new_data=store.new, profile=profile, panel=panel), cwd=guest.WORK,
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            try:
                yield vm, panel
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    try:
                        vm.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        vm.kill()
                        vm.wait()
                store.acknowledge(boot_log)


def running_viewer(port, profile):
    # A busy port alone could be another app or a different checkout.
    try:
        with (guest.WORK / "guest.lock").open("rb") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                return False
        with contextlib.closing(HTTPConnection("127.0.0.1", port, timeout=3)) as client:
            client.request("GET", "/")
            response = client.getresponse()
            mode = b'profile' if profile else b'library'
            page = response.read(8192)
            return (response.status == 200 and b"<title>Kindle Home" in page
                    and b'<body data-mode="' + mode + b'">' in page)
    except (OSError, HTTPException):
        return False


def open_viewer(url):
    if os.environ.get("WSL_DISTRO_NAME"):
        # Open the Windows default browser only after validating the listener.
        try:
            if subprocess.run(["cmd.exe", "/d", "/c", "start", "", url]).returncode == 0:
                return
        except OSError:
            pass
    elif webbrowser.open(url):
        return
    print(f"Open {url} in your browser.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--profile", action="store_true", help="Run native Home and Notebooks on the offline profile disk")
    args = parser.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), viewer.Handler)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        if not running_viewer(args.port, args.profile):
            raise SystemExit(f"Port {args.port} is busy. Check the running emulator or close the app using this port.") from None
        url = f"http://127.0.0.1:{args.port}/"
        print(f"Stock viewer already running at {url}")
        if args.open:
            open_viewer(url)
        return
    with server as http, virtual_machine(profile=args.profile) as (vm, panel):
        http.display = viewer.Display(panel)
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
            open_viewer(url)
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
