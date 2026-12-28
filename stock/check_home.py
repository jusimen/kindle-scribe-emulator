"""Read-only end-to-end check of the local VM. Run with make stock-check."""
import argparse
from pathlib import Path
from statistics import median
import struct
import time
import urllib.request
import zlib

HERE = Path(__file__).resolve().parent
REQUIRED = (
    "KPPMainApp.js.hbc: OK",
    "Mounted personal library",
    "Lab inbox imported",
    "Launching wetink (",
    "Device profile 1860 x 2480",
    "Stock Java framework ready",
    "Library scan requested",
    "KPP service ready",
    "Active application com.lab126.KPPMainApp",
    "Local documents in catalog:",
    "Stock notebook service ready",
)


def inspect_image(png):
    # The local viewer emits one grayscale IDAT with unfiltered rows.
    if (png[:8] != b"\x89PNG\r\n\x1a\n" or png[37:41] != b"IDAT" or
            png[16:26] != struct.pack(">IIBB", 1860, 2480, 8, 0)):
        raise ValueError("Unexpected frame format")
    data = zlib.decompressobj().decompress(png[41:], 1861 * 2480 + 1)
    if len(data) != 1861 * 2480:
        raise ValueError("Incomplete display")
    # Ignore the navigation chrome. Reject empty, unpainted application windows.
    content = data[260 * 1861:2250 * 1861]
    return len(set(content)) > 2 and content.count(255) < len(content) - 1000


def timings(url):
    """Compare full and conditional frame requests on the same live screen."""
    for mode in ("Full capture", "Automatic refresh"):
        samples, unchanged, size = [], 0, 0
        headers = {}
        for _ in range(20):
            start = time.perf_counter()
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as r:
                body = r.read(6 * 1024 * 1024)
                samples.append((time.perf_counter() - start) * 1000)
                size += len(body)
                unchanged += r.status == 204
                if mode == "Automatic refresh" and r.headers.get("ETag"):
                    headers["If-None-Match"] = r.headers["ETag"]
        print(f"{mode} — median {median(samples):.2f} ms, {unchanged}/{len(samples)} skipped, {size:,} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--timeout", type=int, default=480)
    parser.add_argument("--timings", action="store_true", help="Time local display requests without sending taps")
    args = parser.parse_args()
    log = HERE / "work/home-boot.log"
    url = f"http://127.0.0.1:{args.port}/frame"
    end = time.monotonic() + args.timeout
    last = None
    while time.monotonic() < end:
        boot = log.read_text(errors="replace") if log.exists() else ""
        if "Boot stopped:" in boot:
            raise SystemExit("Guest startup failed. Inspect stock/work/home-boot.log.")
        profile = "Offline reader ready" in boot
        screen = "Home" if profile else "Library"
        markers = ("Mapped APPID:KPP-HOME", "Offline notebook catalog ready") if profile else ("Mapped APPID:KPP-LIBRARY",)
        missing = next((msg for msg in REQUIRED + markers if msg not in boot), None)
        if not missing:
            try:
                with urllib.request.urlopen(url, timeout=10) as r:
                    image = r.read(6 * 1024 * 1024)
                if inspect_image(image):
                    print(f"Stock {screen} mapped. Catalog and notebook services ready. Live 1860 × 2480 frame received.")
                    break
                missing = "a painted application window"
            except (OSError, ValueError, zlib.error):
                missing = "a live KPP frame from the local viewer"
        if last != missing:
            print("Waiting for", missing, flush=True)
            last = missing
        time.sleep(2)
    else:
        raise SystemExit("Check timed out. Start make stock-home in a separate terminal and inspect stock/work/home-boot.log.")
    if args.timings:
        timings(url)


if __name__ == "__main__":
    main()
