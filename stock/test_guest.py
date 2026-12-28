"""Check stock guest isolation, launch settings and local storage."""
import errno
import fcntl
import os
import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import guest, viewer, check_home, home, local


class LauncherTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(guest, "WORK", work))
        self.lock = self.enterContext((work / "guest.lock").open("a"))
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.enterContext(patch("sys.argv", ["stock.home", "--profile", "--open"]))
        self.enterContext(patch.object(home, "ThreadingHTTPServer", side_effect=OSError(errno.EADDRINUSE, "busy")))
        self.enterContext(patch.object(home, "signal"))
        self.enterContext(patch.object(os, "umask"))
        self.browser = self.enterContext(patch.object(home, "open_viewer"))
        self.vm = self.enterContext(patch.object(home, "virtual_machine"))
        self.client = self.enterContext(patch.object(home, "HTTPConnection")).return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200

    def test_relaunch_opens_existing_home_without_booting(self):
        self.response.read.return_value = viewer.FILES["/"][0].read_bytes().replace(b'data-mode="library"', b'data-mode="profile"')
        home.main()
        self.browser.assert_called_once_with("http://127.0.0.1:8766/")
        self.vm.assert_not_called()

    def test_busy_port_rejects_other_apps_and_library(self):
        for page in (b"other app", viewer.FILES["/"][0].read_bytes()):
            self.response.read.return_value = page
            with self.assertRaisesRegex(SystemExit, "Port 8766 is busy"):
                home.main()
        self.browser.assert_not_called()
        self.vm.assert_not_called()

    def test_without_guest_lock_does_not_contact_listener(self):
        fcntl.flock(self.lock, fcntl.LOCK_UN)
        self.assertFalse(home.running_viewer(8766, True))
        self.client.request.assert_not_called()


class BrowserTests(unittest.TestCase):
    url = "http://127.0.0.1:8766/"

    def test_desktop_uses_default_browser(self):
        with patch.dict(os.environ, WSL_DISTRO_NAME=""), patch.object(home.webbrowser, "open") as browser:
            home.open_viewer(self.url)
            browser.assert_called_once_with(self.url)

    def test_wsl_starts_windows_browser(self):
        with patch.dict(os.environ, WSL_DISTRO_NAME="Debian"), patch.object(home.subprocess, "run") as run:
            run.return_value.returncode = 0
            home.open_viewer(self.url)
            run.assert_called_once_with(["cmd.exe", "/d", "/c", "start", "", self.url])

    def test_wsl_without_interop_prints_address(self):
        with (patch.dict(os.environ, WSL_DISTRO_NAME="Ubuntu"),
              patch.object(home.subprocess, "run", side_effect=FileNotFoundError),
              patch("builtins.print") as output):
            home.open_viewer(self.url)
            self.assertIn(self.url, output.call_args.args[0])


class GuestTests(unittest.TestCase):
    def test_profile_is_local_and_isolated(self):
        args = guest.command("init.cpio", data=True, profile=True)
        self.assertIn("if=none,file=../local/profile/userstore.img,format=raw,id=user", args)
        self.assertIn("virtio-blk-device,drive=user,serial=SCRIBEPROFILE", args)
        self.assertNotIn("if=none,file=../local/userstore.img,format=raw,id=user", args)
        self.assertEqual(args[args.index("-nic") + 1], "none")
        self.assertIn("if=none,file=../originals/rootfs.img,format=raw,readonly=on,id=stock", args)
        with self.assertRaises(ValueError):
            guest.command("init.cpio", profile=True)
        with tempfile.TemporaryDirectory() as work, patch.object(guest, "WORK", Path(work)):
            Path(work, "display.cpio.gz").write_bytes(b"compressed")
            self.assertNotIn(b"reader.lua\0", guest.initramfs())
            profile = guest.initramfs(profile=True)
            self.assertIn(b"reader.lua\0", profile)
            self.assertIn(b"catalog.sql\0", profile)
            self.assertIn(b"Offline Scribe", profile)

    def test_profile_catalog_retains_only_the_initial_rollback(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE Nodes(uuid TEXT PRIMARY KEY, node_type TEXT, additional_data TEXT, creation_time INT)")
        catalog = (guest.HERE / "runtime/catalog.sql").read_text()
        db.executescript("\n".join(line for line in catalog.splitlines() if not line.startswith(".")))
        for key, kind, incomplete, deletion, age in [
                ("local", "STANDALONE_NOTEBOOK", True, 0, 1),
                ("old", "STANDALONE_NOTEBOOK", True, 0, 3600),
                ("done", "STANDALONE_NOTEBOOK", False, 0, 1),
                ("removed", "STANDALONE_NOTEBOOK", True, 1, 1),
                ("other", "FOLDER", True, 0, 1)]:
            db.execute("""INSERT INTO Nodes VALUES(?, ?, json_object('notebook_incomplete', ?,
                       'sync_status','PENDING_CREATION','delete_state',?), strftime('%s','now')-?)""",
                       (key, kind, incomplete, deletion, age))
        db.execute("DELETE FROM Nodes")
        self.assertEqual(db.execute("SELECT uuid FROM Nodes").fetchall(), [("local",)])
        self.assertEqual(db.execute("SELECT uuid FROM OfflineCreates").fetchall(), [("local",)])
        db.execute("DELETE FROM Nodes")
        self.assertEqual(db.execute("SELECT uuid FROM Nodes").fetchall(), [])

    def test_rejects_empty_display_and_invalid_format(self):
        with self.assertRaises(ValueError):
            check_home.inspect_image(b"invalid")
        pixels = bytearray([255]) * (1860 * 2480)
        self.assertFalse(check_home.inspect_image(viewer.png(pixels)))
        pixels[1860*1000:1860*1001] = bytes([0, 100]) * 930
        self.assertTrue(check_home.inspect_image(viewer.png(pixels)))

    def test_isolated_stock_drive(self):
        args = guest.command("init.cpio")
        self.assertEqual(args[args.index("-nic") + 1], "none")
        self.assertIn("-nodefaults", args)
        self.assertEqual(args.count("-drive"), 1)
        self.assertIn("file=../originals/rootfs.img,format=raw,readonly=on", args[args.index("-drive") + 1])
        self.assertNotIn("lab.console=1", args[args.index("-append") + 1])
        self.assertNotIn("lab.data", args[args.index("-append") + 1])
        self.assertEqual(args[args.index("-kernel") + 1], "kernel/identity/zImage")
        self.assertFalse(any("tcp:" in arg for arg in args))

    def test_persistent_drive_order_and_initial_setup(self):
        args = guest.command("init.cpio", data=True, new_data=True)
        drives = [args[i+1] for i, arg in enumerate(args) if arg == "-drive"]
        self.assertEqual(len(drives), 2)
        self.assertIn("file=../local/userstore.img,format=raw,id=user", drives[0])
        self.assertIn("file=../originals/rootfs.img,format=raw,readonly=on,id=stock", drives[1])
        self.assertLess(args.index("virtio-blk-device,drive=user,serial=SCRIBEDATA"),
                        args.index("virtio-blk-device,drive=stock,serial=SCRIBESTOCK"))
        self.assertIn("lab.data=1 lab.newdata=1", args[args.index("-append") + 1])
        with self.assertRaises(ValueError):
            guest.command("init.cpio", new_data=True)

    def test_supervisor_in_ram_only(self):
        with tempfile.TemporaryDirectory() as work, patch.object(guest, "WORK", Path(work)):
            base = b"compressed"
            Path(work, "display.cpio.gz").write_bytes(base)
            archive = guest.initramfs()
        self.assertTrue(archive.startswith(base))
        off = (len(base) + 3) & ~3
        self.assertEqual(archive[off:off+6], b"070701")
        self.assertEqual(int(archive[off+14:off+22], 16), 0o100755)
        self.assertEqual(archive[off+110:off+115], b"init\x00")
        self.assertIn(b"mount -t ext4 -o ro,noload", archive)
        self.assertIn(b"/app/bin/KPPMainApp", archive)
        preference = b"HOME_V3_FIRST_BOOT=false"
        self.assertLess(archive.index(preference), archive.index(b"start framework "))
        self.assertIn(b"app://com.lab126.KPPMainApp?view=KPP_LIBRARY", archive)
        self.assertIn(b"TRAILER!!!\x00", archive)


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "local"
        self.log = self.work / "home-boot.log"
        self.store = local.UserStore(self.root)

    def test_profile_starts_without_an_existing_library(self):
        root = self.work / "fresh"
        store = local.UserStore(root / "profile")
        self.assertTrue(store.new)
        self.assertTrue((root / "profile/books").is_dir())
        self.assertFalse((root / "userstore.img").exists())

    def test_profile_launch_keeps_previous_disk_and_index_separate(self):
        for name in ("display.cpio.gz", "kernel/identity/zImage", "fonts.tar"):
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.store.disk.write_bytes(b"old disk")
        (self.root / "notebooks.json").write_text("old index")
        (self.store.books / "private.txt").write_text("legacy inbox only")
        with (patch.object(guest, "WORK", self.work),
              patch.object(local, "ROOT", self.root),
              patch.object(guest, "font_entries", return_value=b""),
              patch.object(home.shutil, "which", return_value="/mock/qemu"),
              patch.object(home.baseline, "verify_baseline"),
              patch.object(home.baseline, "verify_package"),
              patch.object(home.subprocess, "Popen") as run):
            for first in (True, False):
                with home.virtual_machine(profile=True) as (_, panel):
                    args = run.call_args.args[0]
                    self.assertIn(f"socket,id=panel,path={panel},server=on,wait=off", args)
                    self.assertLess(len(os.fsencode(panel)), 104)
                    self.assertEqual(panel.parent.stat().st_mode & 0o077, 0)
                    archive = Path(args[args.index("-initrd") + 1]).read_bytes()
                    self.assertIn(b"reader.lua\0", archive)
                    self.assertNotIn(b"legacy inbox only", archive)
                    self.assertEqual("lab.newdata=1" in args[args.index("-append") + 1], first)
                    self.assertEqual((self.root / "profile/userstore.img").stat().st_size, local.DISK_SIZE)
                    self.log.write_bytes(b"Lab inbox imported\n")
                self.assertFalse(panel.parent.exists())
        self.assertEqual(self.store.disk.read_bytes(), b"old disk")
        self.assertEqual((self.root / "notebooks.json").read_text(), "old index")

    def test_boot_import_and_reuse(self):
        (self.work / "display.cpio.gz").write_bytes(b"compressed")
        for name in ("fonts.tar", "kernel/identity/zImage"):
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        title = "A book with spaces.TXT"
        book = self.store.books / title
        book.write_bytes(b"Original text")
        make_store = local.UserStore
        with (patch.object(guest, "WORK", self.work),
              patch.object(guest, "font_entries", return_value=b""),
              patch.object(home.shutil, "which", return_value="/mock/qemu"),
              patch.object(home.baseline, "verify_baseline"),
              patch.object(home.baseline, "verify_package"),
              patch.object(local, "UserStore", side_effect=lambda: make_store(self.root)),
              patch.object(home.subprocess, "Popen") as run):
            for first in (True, False):
                with home.virtual_machine():
                    args = run.call_args.args[0]
                    archive = Path(args[args.index("-initrd") + 1]).read_bytes()
                    boot = args[args.index("-append") + 1]
                    self.assertIn("lab.data=1", boot)
                    self.assertEqual("lab.newdata=1" in boot, first)
                    self.assertIn(b"inbox\0", archive)
                    self.assertEqual(b"inbox/" + title.encode() + b"\0" in archive, first)
                    self.assertEqual(local.SAMPLE in archive, first)
                    self.assertEqual(b"Original text" in archive, first)
                    self.assertEqual(self.store.disk.stat().st_size, 2 * 1024**3)
                    if first:
                        self.assertLess(self.store.disk.stat().st_blocks * 512, local.DISK_SIZE)
                        with self.store.disk.open("r+b") as image:
                            image.write(b"persistent data")
                    self.log.write_bytes(b"Lab inbox imported\r\n")
        self.assertEqual(book.read_bytes(), b"Original text")
        with self.store.disk.open("rb") as image:
            self.assertEqual(image.read(15), b"persistent data")

    def test_copy_failure_retries_without_sample(self):
        for name in ("title.pdf", "another.MOBI", ".hidden.txt", "skip.zip"):
            (self.store.books / name).write_bytes(b"book")
        (self.store.books / "folder").mkdir()
        (self.store.books / "folder/nested.txt").touch()
        names = {"title.pdf", "another.MOBI"}
        self.assertEqual(set(self.store.inbox()), names | {local.SAMPLE_NAME})
        self.store.prepare_disk()
        self.log.write_bytes(b"Copy failed\n")
        self.store.acknowledge(self.log)
        self.assertEqual(set(local.UserStore(self.root).inbox()), names)

    def test_rejects_replaced_and_wrong_size_images(self):
        self.store.disk.write_bytes(b"do not format")
        with self.assertRaises(FileExistsError):
            self.store.prepare_disk()
        with self.assertRaises(ValueError):
            local.UserStore(self.root)
        self.assertEqual(self.store.disk.read_bytes(), b"do not format")

    def test_links_and_paths_are_rejected(self):
        outside = self.work / "outside"
        outside.write_bytes(b"private")
        link = self.store.books / "book.txt"
        for create_link in (os.symlink, os.link):
            create_link(outside, link)
            with self.assertRaises((OSError, ValueError)):
                self.store.inbox()
            link.unlink()
        self.store.disk.symlink_to(outside)
        with self.assertRaises(ValueError):
            local.UserStore(self.root)
        (self.work / "display.cpio.gz").touch()
        with patch.object(guest, "WORK", self.work):
            for name in ("/init", "../init", "bad\\path.txt", "bad\x00.txt"):
                with self.assertRaises(ValueError):
                    guest.initramfs({name: b"content"})

    def test_limits_apply_before_disk_creation(self):
        for name in ("1.txt", "2.txt"):
            (self.store.books / name).write_bytes(b"1234")
        for limit in ("FILE_LIMIT", "BATCH_LIMIT", "BOOK_LIMIT"):
            with patch.object(local, limit, 1), self.assertRaises(ValueError):
                self.store.inbox()
        self.assertFalse(self.store.disk.exists())
