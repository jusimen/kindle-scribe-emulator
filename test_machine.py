"""Integration checks against the ARM image built by make firmware."""
import struct
import unittest
import zlib

from machine import HEIGHT, ROOT, STORE, WIDTH, Machine, pack_input, png


class StarterTests(unittest.TestCase):
    def test_tap_moves_crosshair(self):
        guest = Machine(ROOT / "build/starter.elf")
        self.addCleanup(guest.close)
        guest.boot()
        self.assertEqual(guest.scene, "Custom")
        self.assertEqual(guest.pixels()[0], 0)
        guest.dispatch("tap", [[0, 0, 512]])
        self.assertEqual(guest.pixels()[0], 255)
        self.assertEqual(guest.pixels()[WIDTH * 10 + WIDTH // 2], 0)


class MachineTests(unittest.TestCase):
    def setUp(self):
        self.guest = Machine(ROOT / "build/scribe.elf")
        self.addCleanup(self.guest.close)
        self.guest.boot()
        self.assertEqual(self.guest.scene, "Home")

    def tap(self, x, y, scene):
        self.guest.dispatch("tap", [[x, y, 512]])
        self.assertEqual(self.guest.scene, scene)

    def send(self, kind, scene):
        self.guest.dispatch(kind, [])
        self.assertEqual(self.guest.scene, scene)

    def content(self):
        # Exclude the clock, which can tick between two otherwise equal frames.
        return self.guest.pixels()[150 * WIDTH:]

    def test_library_reader_and_wake(self):
        self.tap(700, 2300, "Library")
        self.tap(850, 1020, "Reader")
        first = self.content()
        self.send("next", "Reader")
        second = self.content()
        self.assertNotEqual(first, second)
        self.send("power", "Sleep")
        self.send("next", "Sleep")
        self.tap(900, 1280, "Reader")
        self.assertEqual(self.content(), second)
        self.send("prev", "Reader")
        self.assertEqual(self.content(), first)
        self.send("back", "Library")
        self.send("home", "Home")

    def test_notebook_ink_reboot_and_undo(self):
        self.tap(1160, 2300, "Notebook")
        middle = 900 * WIDTH + 600
        blank = self.guest.pixels()[middle]
        self.guest.dispatch("ink", [[460, 900, 100], [740, 900, 950]])
        self.assertLess(self.guest.pixels()[middle], blank)
        self.guest.boot()
        self.assertEqual(self.guest.scene, "Home")
        self.tap(1160, 2300, "Notebook")
        self.assertLess(self.guest.pixels()[middle], blank)
        self.tap(1460, 250, "Notebook")
        self.assertEqual(self.guest.pixels()[middle], blank)

    def test_settings_change_reader_and_show_grayscale(self):
        self.tap(600, 700, "Reader")
        standard = self.content()
        self.send("back", "Home")
        self.tap(1700, 255, "Settings")
        row = self.guest.pixels()[1450 * WIDTH:1451 * WIDTH]
        self.assertEqual(row[152:1764:104], bytes(range(0, 256, 17)))
        self.tap(500, 530, "Settings")
        self.send("back", "Home")
        self.tap(600, 700, "Reader")
        self.assertNotEqual(self.content(), standard)

    def test_eraser_restores_ruling_and_clear_requires_confirmation(self):
        self.tap(1160, 2300, "Notebook")
        ruled = WIDTH * 864 + 500
        shade = self.guest.pixels()[ruled]
        self.guest.dispatch("ink", [[500, 800, 700], [500, 910, 700]])
        self.assertLess(self.guest.pixels()[ruled], shade)
        self.tap(1250, 254, "Notebook")
        self.assertTrue(self.guest.erasing)
        self.guest.dispatch("ink", [[500, 864, 200]])
        self.assertEqual(self.guest.pixels()[ruled], shade)
        self.tap(1460, 250, "Notebook")  # undo eraser
        self.tap(1700, 254, "Notebook")
        self.assertLess(self.guest.pixels()[ruled], shade)
        self.tap(1700, 254, "Notebook")
        self.assertEqual(self.guest.pixels()[ruled], shade)

    def test_png_preserves_grayscale_surface(self):
        frame = self.guest.pixels()
        self.assertEqual(len(frame), 1860 * 2480)
        data = png(frame)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack_from(">IIBB", data, 16), (WIDTH, HEIGHT, 8, 0))
        self.assertEqual(data[37:41], b"IDAT")
        rows = zlib.decompress(data[41:])
        self.assertEqual(len(rows), HEIGHT * (WIDTH + 1))
        self.assertEqual(rows[::WIDTH + 1], bytes(HEIGHT))  # unfiltered scanlines
        self.assertEqual(b"".join(rows[i + 1:i + WIDTH + 1]
                                  for i in range(0, len(rows), WIDTH + 1)), frame)

    @unittest.skipUnless(STORE.is_file(), "make store enables the Mac preview")
    def test_store_handoff_and_resume(self):
        self.tap(1620, 2300, "Apps")
        self.tap(900, 510, "KPM Store")
        home = self.guest.pixels()
        self.assertEqual(len(home), WIDTH * HEIGHT)
        self.tap(560, 2300, "KPM Store")
        categories = self.guest.pixels()
        self.assertNotEqual(categories, home)
        self.send("power", "Sleep")
        self.send("power", "KPM Store")
        self.assertEqual(self.guest.pixels(), categories)
        self.send("back", "KPM Store")
        self.assertEqual(self.guest.pixels(), home)
        self.send("home", "Home")
        self.assertIsNone(self.guest.store)


class InputTests(unittest.TestCase):
    def test_rejects_malformed_points_and_strokes(self):
        for kind, points in [
            ("tap", []), ("tap", [[-1, 0, 0]]), ("tap", [[0, HEIGHT, 0]]),
            ("ink", [[WIDTH, 0, 0]]), ("ink", [[0, 0, 1025]]), ("ink", [[0, 1]]),
            ("ink", []), ("ink", [[0, 0, 0]] * 1025), ("tap", [[True, 1, 1]]),
        ]:
            with self.subTest(kind=kind, count=len(points), first=points[:1]):
                with self.assertRaises(ValueError):
                    pack_input(kind, points)
