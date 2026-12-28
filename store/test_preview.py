"""Exercise the built store-preview subprocess from an unrelated directory."""

import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


PREVIEW = Path(__file__).resolve().parents[1] / "build" / "store-preview"
PIXELS = 1860 * 2480


@unittest.skipUnless(PREVIEW.is_file(), "make store enables the Mac preview")
class StorePreviewTests(unittest.TestCase):
    def replay(self, commands):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                [PREVIEW], input=commands, capture_output=True, check=True, timeout=15,
                cwd=home, env=dict(os.environ, TMPDIR=home),
            )
            self.assertEqual(list(Path(home).iterdir()), [])
        return io.BytesIO(result.stdout)

    def frame(self, stream):
        self.assertEqual(stream.readline(), b"frame\n")
        gray = stream.read(PIXELS)
        self.assertEqual(len(gray), PIXELS)
        return gray

    def test_navigation_and_exit(self):
        # Categories, Back, Settings, Exit to Library.
        stream = self.replay(b"frame\ntap 560 2300\nback\ntap 1700 2300\ntap 900 1290\n")
        home = self.frame(stream)
        self.assertNotEqual(self.frame(stream), home)
        self.assertEqual(self.frame(stream), home)
        self.assertNotEqual(self.frame(stream), home)
        self.assertEqual(stream.read(), b"exit\n")

    def test_install_is_session_only_and_eof_cleans_up(self):
        # First catalog entry, Install, Confirm. The installed badge turns black.
        stream = self.replay(b"frame\ntap 600 610\ntap 600 2000\ntap 1300 2000\n")
        home = self.frame(stream)
        self.frame(stream)
        self.frame(stream)
        badge = 480 * 1860 + 1320
        self.assertEqual(home[badge], 255)
        self.assertEqual(self.frame(stream)[badge], 0)
        self.assertEqual(stream.read(), b"")
        self.assertEqual(self.frame(self.replay(b"frame\n")), home)


if __name__ == "__main__":
    unittest.main()
