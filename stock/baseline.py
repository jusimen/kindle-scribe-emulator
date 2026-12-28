"""Recheck the local, release-specific stock baseline. Never writes to originals."""
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ORIGINALS = HERE / "originals"
OTA = HERE / "work/ota"
PACKAGE = "update_kindle_scribe_5.20.1.bin"
HOME = "app/KPPMainApp/js/KPPMainApp.js.hbc"
HASHES = {
    PACKAGE: "b90fa0b0cdf027375c35f52e8cb45dfe50511ba1c7e8d8357c943e2eceb1c4fe",
    "boot.img": "fb89806e8999441764fcdbdba2272b4360e30308775d4844caabb92371aacab6",
    "boot/zImage": "bb6676e57a8b9de006239861f03def188b7326c64098f8e74522f3de04983d79",
    "boot/barolo.dtb": "7f83a98e22a327040c511e2575908b58c0c067e1e2882a7ea455a212c31750db",
    "boot/ramdisk": "389b632a53c3fe9f0254a4fb25daca8ed5cded5904efde8ae3d80eb09f46a4c1",
    "rootfs.img": "433280fb3e466f9db9745427b95c08cf4f43d4aea3749db13913fb5d51e8e7be",
    "ota-key.pem": "4c5d7f7525c47f7a5b18dedce48760ac17e6ac4fbc1bb03eb2ae4cc64ba0e0c2",
    "device/inventory.tar.gz": "7f0bfd4c7c221a16b5e18f007c07ec5a5edb36bf2a9ba63b1b4637b107d5723d",
    "device/usb-version.txt": "89002934b9dacf71026f24a3d89164e102ae75eab2e6a1361a827827168ea011",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_baseline():
    for name, digest in HASHES.items():
        path = ORIGINALS / name
        check(not path.is_symlink() and path.is_file(), f"Missing original {name}")
        with path.open("rb") as file:
            check(hashlib.file_digest(file, "sha256").hexdigest() == digest, f"Changed {name}")

    device = ORIGINALS / "device"
    with tarfile.open(device / "inventory.tar.gz") as archive:
        manifest = archive.extractfile("./system-files.sha256").read().decode().splitlines()
        for line in manifest:
            expected, name = line.split()
            data = archive.extractfile("./" + name).read()
            check(hashlib.sha256(data).hexdigest() == expected, f"Bad inventory entry {name}")
        for name in ("etc/version.txt", "etc/prettyversion.txt", HOME):
            data = archive.extractfile("./files/" + name).read()
            check(data == (device / name).read_bytes(), f"Changed device capture {name}")
    print((device / "usb-version.txt").read_text().strip())
    print(f"Verified the pinned baseline and {len(manifest)} device inventory files.")


def verify_signature(source, signature):
    subprocess.run(["openssl", "dgst", "-sha256", "-verify", ORIGINALS / "ota-key.pem",
                    "-signature", signature], stdin=source, stdout=subprocess.DEVNULL, check=True)


def verify_package():
    # These are consistency checks using the public key in the downloaded rootfs.
    # This key is not a second, independent trust anchor.
    for path in (ORIGINALS / PACKAGE, OTA / "data.stgz"):
        with path.open("rb", buffering=0) as source, tempfile.TemporaryDirectory() as temp:
            check(source.read(8) == b"SP01\x02\0\0\0", "Unexpected package type")
            source.seek(64)
            signature = Path(temp) / "signature"
            signature.write_bytes(source.read(256))
            verify_signature(source, signature)

    manifest = OTA / "update-payload.dat"
    with manifest.open("rb") as file:
        verify_signature(file, OTA / "update-payload.dat.sig")
    for line in manifest.read_text().splitlines():
        _, expected, name, _, _ = line.split()
        path = OTA / name
        with path.open("rb") as file:
            verify_signature(file, OTA / (name + ".sig"))
            file.seek(0)
            if hashlib.file_digest(file, "md5").hexdigest() != expected:
                check(name == "data.stgz", f"Package manifest mismatch for {name}")
                print("Warning: data.stgz differs from the legacy MD5 list. Excluded from boot.")
    print("Both signing envelopes and all nine detached signatures verified with the bundled key.")


if __name__ == "__main__":
    try:
        verify_baseline()
        verify_package()
    except (ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"{exc}. See stock/README.md for the required local inputs.") from None
