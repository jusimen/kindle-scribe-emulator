"""HTTP and serial protocol checks. No VM or live display needed."""
import io
import json
import struct
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

from . import viewer


ORIGIN = "http://127.0.0.1:8766"


def request(server, path, event=None, origin=ORIGIN, host="127.0.0.1:8766",
            match=None, with_tag=False, rows=False):
    method = "POST" if event is not None else "GET"
    body = json.dumps(event).encode() if event is not None else b""
    headers = [f"{method} {path} HTTP/1.1", "Host: " + host, "Content-Type: application/json",
               f"Content-Length: {len(body)}"]
    if origin:
        headers.append("Origin: " + origin)
    if match is not None:
        headers.append("If-None-Match: " + match)
    if rows:
        headers.append("X-Frame-Rows: 1")
    conn, response = Mock(), io.BytesIO()
    conn.makefile.return_value = io.BytesIO(("\r\n".join(headers) + "\r\n\r\n").encode() + body)
    conn.sendall.side_effect = response.write
    viewer.Handler(conn, ("127.0.0.1", 1), server)
    head, data = response.getvalue().split(b"\r\n\r\n", 1)
    if with_tag or rows:
        tag = next((line[6:].decode() for line in head.splitlines() if line.startswith(b"ETag: ")), None)
        if rows:
            row = next((int(line.split()[1]) for line in head.splitlines() if line.startswith(b"X-Frame-Row: ")), None)
            return int(head.split()[1]), data, tag, row
        return int(head.split()[1]), data, tag
    return int(head.split()[1]), data


class ConnectionTests(unittest.TestCase):
    def test_reconnect_discards_old_frames_before_input(self):
        display = viewer.Display()
        self.addCleanup(display.close)
        with patch.object(viewer.socket, "socket") as factory, \
                patch.object(viewer.secrets, "token_hex", return_value="b" * 32):
            channel = factory.return_value
            stale = b"F" + bytes(16000) + b"sync " + b"a" * 32
            channel.recv.side_effect = [stale, b"+sync b", b"b" * 31, b"+"]
            self.assertTrue(display.request("press", "42", "1", "2"))
            self.assertEqual([call.args[0] for call in channel.sendall.call_args_list],
                             [b"sync " + b"b"*32 + b"\n", b"press 42 1 2\n"])

    def test_no_input_sent_when_connection_fails(self):
        display = viewer.Display()
        with patch.object(viewer.socket, "socket") as factory:
            channel = factory.return_value
            channel.recv.side_effect = [b"F" + bytes(512), b""]
            with self.assertRaises(OSError):
                display.request("back")
            channel.sendall.assert_called_once()
            self.assertTrue(channel.sendall.call_args.args[0].startswith(b"sync "))
            channel.close.assert_called_once()


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.server = SimpleNamespace(server_port=8766, display=viewer.Display())
        self.enterContext(patch.object(self.server.display, "_synchronize"))
        self.socket = self.enterContext(patch.object(viewer.socket, "socket"))
        self.channel = self.socket.return_value
        self.addCleanup(self.server.display.close)

    def test_frame_and_missing_window(self):
        self.channel.recv.side_effect = [b"-", b"F"]
        row = bytes(i % 256 for i in range(1860))
        pixels = io.BytesIO(row * 2480)
        self.channel.recv_into.side_effect = lambda dest: pixels.readinto(dest[:65001])
        self.assertEqual(request(self.server, "/frame")[0], 503)
        code, frame = request(self.server, "/frame", origin=None)
        self.assertEqual(code, 200)
        self.assertTrue(frame.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack_from(">IIBB", frame, 16), (1860, 2480, 8, 0))
        self.assertEqual(zlib.decompress(frame[41:]), (b"\x00" + row) * 2480)
        self.channel.connect.assert_called_once_with(str(viewer.SOCKET))
        self.channel.sendall.assert_called_with(b"frame\n")

    def test_reconnect_after_truncated_frame(self):
        self.channel.recv.side_effect = [b"F", b"-"]
        self.channel.recv_into.return_value = 0
        self.assertEqual(request(self.server, "/frame"), (503, b"Display unavailable"))
        self.channel.close.assert_called_once()
        self.assertEqual(request(self.server, "/frame"), (503, b"No KPP window available"))
        self.assertEqual(self.socket.call_count, 2)

    def frame(self, match=None):
        return request(self.server, "/frame", match=match, with_tag=True)

    def test_only_matching_opted_in_tab_gets_row_png(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 4)))
        self.channel.recv.side_effect = [b"F", b"R", b"=", b"R", b"R", b"="]
        data = (b"abcdefghijklmnop" + struct.pack(">HH", 1, 2) + b"12345678"
                + struct.pack(">HH", 3, 1) + b"wxyz" + struct.pack(">HH", 0, 1) + b"ABCD")
        self.channel.recv_into.side_effect = io.BytesIO(data).readinto

        def rows(tag=None):
            return request(self.server, "/frame", match=tag, rows=True)

        code, full, tag, offset = rows()
        self.assertEqual((code, offset, struct.unpack_from(">II", full, 16)), (200, None, (4, 4)))
        code, strip, newer, offset = rows(tag)
        self.assertEqual((code, offset, struct.unpack_from(">II", strip, 16)), (200, 1, (4, 2)))
        self.assertEqual(zlib.decompress(strip[41:]), b"\x001234\x005678")
        # A stale tag needs all rows, with or without a new guest update.
        _, full, catchup, offset = rows(tag)
        self.assertEqual((catchup, offset), (newer, None))
        self.assertEqual(zlib.decompress(full[41:]), b"\0abcd\x001234\x005678\0mnop")
        _, full, catchup, offset = rows(tag)
        self.assertIsNone(offset)
        self.assertEqual(zlib.decompress(full[41:]), b"\0abcd\x001234\x005678\0wxyz")
        _, strip, last, offset = rows(catchup)
        self.assertEqual(offset, 0)
        self.assertEqual(zlib.decompress(strip[41:]), b"\0ABCD")
        self.assertEqual(rows(last), (204, b"", last, None))

    def test_duplicate_guest_pixels_keep_tag_and_encoded_image(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        encode = self.enterContext(patch.object(viewer, "png", wraps=viewer.png))
        self.channel.recv.side_effect = [b"F", b"F", b"R", b"F", b"F"]
        data = b"abcdefgh" * 2 + struct.pack(">HH", 1, 1) + b"efgh" + b"abcdefgh" * 2
        self.channel.recv_into.side_effect = io.BytesIO(data).readinto
        first = self.frame()
        tag = first[2]
        self.assertEqual(self.frame(tag), (204, b"", tag))
        self.assertEqual(request(self.server, "/frame", match=tag, rows=True), (204, b"", tag, None))
        self.assertEqual(self.frame('"stale"'), first)
        self.assertEqual(encode.call_count, 1)
        self.assertEqual(self.frame()[:2], first[:2])
        self.channel.sendall.assert_called_with(b"frame\n")

    def test_fragmented_row_updates_preserve_other_rows_and_older_snapshots(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 4)))
        self.channel.recv.side_effect = [b"F", b"R", b"R", b"=", b"="]
        data = io.BytesIO(b"abcdefghijklmnop" + struct.pack(">HH", 1, 2) + b"12345678"
                          + struct.pack(">HH", 3, 1) + b"wxyz")
        self.channel.recv_into.side_effect = lambda dest: data.readinto(dest[:3])
        _, _, tag = self.frame()
        previous = self.server.display.latest
        _, middle, middle_tag = self.frame(tag)
        self.assertNotEqual(tag, middle_tag)
        self.assertEqual(previous.pixels, b"abcdefghijklmnop")
        self.assertEqual(zlib.decompress(middle[41:]), b"\0abcd\x001234\x005678\0mnop")
        latest = self.frame(middle_tag)
        self.assertEqual(zlib.decompress(latest[1][41:]), b"\0abcd\x001234\x005678\0wxyz")
        self.assertEqual(self.frame(tag), latest)
        self.assertEqual(self.frame(latest[2]), (204, b"", latest[2]))

    def test_invalid_or_incomplete_rows_force_full_refresh(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        for rows in (b"\x00", struct.pack(">HH", 0, 0), struct.pack(">HH", 1, 2),
                     struct.pack(">HH", 1, 1) + b"xyz"):
            with self.subTest(rows=rows):
                self.channel.recv.side_effect = [b"F", b"R", b"F"]
                self.channel.recv_into.side_effect = io.BytesIO(b"abcdefgh" + rows).readinto
                _, _, tag = self.frame()
                self.assertEqual(self.frame(tag), (503, b"Display unavailable", None))
                self.assertIsNone(self.server.display.channel)
                self.channel.recv_into.side_effect = io.BytesIO(b"12345678").readinto
                self.assertEqual(self.frame(tag)[0], 200)
                self.channel.sendall.assert_called_with(b"frame\n")

    def test_rows_are_rejected_without_a_base_or_on_forced_refresh(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        self.channel.recv.side_effect = [b"R", b"F", b"R"]
        self.channel.recv_into.side_effect = io.BytesIO(b"abcdefgh").readinto
        with self.assertRaises(OSError):
            self.server.display.request("poll")
        self.channel.sendall.assert_called_with(b"frame\n")
        self.assertEqual(self.frame()[0], 200)
        self.assertEqual(self.frame(), (503, b"Display unavailable", None))
        self.assertIsNone(self.server.display.latest)

    def test_multi_tab_polls_encode_each_capture_once(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        encode = self.enterContext(patch.object(viewer, "png", wraps=viewer.png))
        self.channel.recv.side_effect = [b"F", b"=", b"F", b"=", b"=", b"F"]
        self.channel.recv_into.side_effect = io.BytesIO(b"A"*8 + b"B"*8 + b"C"*8).readinto
        code, first, tag = self.frame()
        self.assertEqual(code, 200)
        self.assertRegex(tag, r'^"[0-9a-f]+"$')
        self.assertEqual(self.frame(tag), (204, b"", tag))
        updated = self.frame(tag)
        self.assertEqual(updated[0], 200)
        self.assertNotEqual(first, updated[1])
        self.assertNotEqual(tag, updated[2])
        # Another tab missed the last change. The guest has no further damage.
        self.assertEqual(self.frame(tag), updated)
        self.assertEqual(self.frame(updated[2]), (204, b"", updated[2]))
        self.assertEqual(encode.call_count, 2)
        self.assertEqual(self.frame()[0], 200)
        self.assertEqual(encode.call_count, 3)
        self.assertEqual([call.args[0] for call in self.channel.sendall.call_args_list],
                         [b"frame\n", b"poll\n", b"poll\n", b"poll\n", b"poll\n", b"frame\n"])

    def test_missing_window_and_partial_reply_invalidate_tags(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        self.channel.recv.side_effect = [b"F", b"-", b"F", b"F", b"F"]
        self.channel.recv_into.side_effect = [8, 8, 3, 0, 8]
        code, _, tag = self.frame('"stale-after-restart"')
        self.assertEqual(code, 200)
        self.assertEqual(self.frame(tag), (503, b"No KPP window available", None))
        code, _, second = self.frame(tag)
        self.assertEqual(code, 200)
        self.assertNotEqual(second, tag)
        self.assertEqual(self.frame(second), (503, b"Display unavailable", None))
        self.assertEqual(self.frame(second)[0], 200)
        self.assertEqual(self.socket.call_count, 2)
        self.assertEqual([call.args[0] for call in self.channel.sendall.call_args_list],
                         [b"frame\n", b"poll\n", b"frame\n", b"poll\n", b"frame\n"])

    def test_raw_poll_and_strict_serial_replies(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        self.channel.recv.side_effect = [b"F", b"=", b"-", b"=", b"=", b"+"]
        self.channel.recv_into.side_effect = io.BytesIO(b"abcdefgh").readinto
        display = self.server.display
        self.assertEqual(display.request("poll"), b"abcdefgh")
        self.assertIs(display.request("poll"), False)
        self.assertIsNone(display.request("poll"))
        for command in ("frame", "back", "poll"):
            with self.assertRaises(OSError):
                display.request(command)

    def test_input_and_new_frames_can_overtake_slow_encoding(self):
        self.enterContext(patch.object(viewer, "SIZE", (4, 2)))
        display = self.server.display
        self.channel.recv.side_effect = [b"F", b"+", b"F", b"="]
        self.channel.recv_into.side_effect = io.BytesIO(b"A"*8 + b"B"*8).readinto
        newer = []
        original_png = viewer.png
        original_send = viewer.Handler.send

        def encode(pixels, width):
            self.assertFalse(display.lock.locked())
            if pixels[0] == ord("A"):
                self.assertTrue(display.request("back"))
                newer.append(self.frame())
            return original_png(pixels, width)

        def send(handler, *args, **kwargs):
            self.assertFalse(display.lock.locked())
            original_send(handler, *args, **kwargs)

        with patch.object(viewer, "png", encode), patch.object(viewer.Handler, "send", send):
            _, old, tag = self.frame()
            self.assertNotEqual(old, newer[0][1])
            self.assertEqual(self.frame(tag), newer[0])

    def test_input_commands(self):
        self.channel.recv.return_value = b"+"
        for kind, points in [("tap", [30, 70]), ("drag", [0, 0, 1859, 2479])]:
            event = {"kind": kind, "points": points}
            self.assertEqual(request(self.server, "/input", event)[0], 204)
            self.channel.sendall.assert_called_with((" ".join([kind, *map(str, points)]) + "\n").encode())
        self.channel.recv.return_value = b""
        self.assertEqual(request(self.server, "/input", event)[0], 503)
        self.assertEqual(self.channel.sendall.call_count, 3)  # No replay on disconnect.

    def test_notebook_action_only_on_acknowledged_taps_and_releases(self):
        self.channel.recv.side_effect = [b"+", b"N", b"N", b"+"]
        # Identical coordinates can hit the tab or a different window.
        tap = {"kind": "tap", "points": [1160, 2400]}
        self.assertEqual(request(self.server, "/input", tap), (204, b""))
        for event in (tap, {**tap, "kind": "release", "id": 13}):
            status, body = request(self.server, "/input", event)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), {"action": "notebooks"})
        self.assertEqual(request(self.server, "/input", tap), (204, b""))

    def test_unexpected_notebook_reply_disconnects_the_bridge(self):
        self.channel.recv.return_value = b"N"
        for command in ("frame", "poll", "press", "move", "pen", "cancel", "drag", "back", "notebook"):
            with self.subTest(command=command), self.assertRaises(OSError):
                self.server.display.request(command)
            self.assertIsNone(self.server.display.channel)

    def test_back_only_allows_a_fixed_command(self):
        self.channel.recv.return_value = b"+"
        event = {"kind": "back", "points": []}
        self.assertEqual(request(self.server, "/input", event)[0], 204)
        self.channel.sendall.assert_called_once_with(b"back\n")
        for invalid in [{"kind": "back", "points": [1, 2]}, {"kind": "back\nframe", "points": []}]:
            self.assertEqual(request(self.server, "/input", invalid)[0], 400)

    def test_stream_keeps_curves_and_releases_on_cancel(self):
        self.channel.recv.return_value = b"+"
        for kind, points in [
            ("press", [100, 100]),
            ("move", [200, 80, 320, 100, 280, 150, 200, 170]),
            ("move", [1859, 2479] * 32),
            ("release", [160, 200]),
            ("press", [400, 400]),
            ("cancel", []),
        ]:
            event = {"kind": kind, "id": 893, "points": points}
            self.assertEqual(request(self.server, "/input", event)[0], 204)
            command = " ".join([kind, "893", *map(str, points)]) + "\n"
            self.channel.sendall.assert_called_with(command.encode())
        self.assertEqual(self.channel.sendall.call_count, 6)
        self.channel.connect.assert_called_once()

    def test_virtual_digitizer_uses_separate_down_event(self):
        self.channel.recv.return_value = b"+"
        event = {"kind": "pen", "id": 13, "points": [901, 711]}
        self.assertEqual(request(self.server, "/input", event)[0], 204)
        self.channel.sendall.assert_called_with(b"pen 13 901 711\n")
        for points in [[0, 0, 1, 1], [1, -3], ["1", 2]]:
            event["points"] = points
            self.assertEqual(request(self.server, "/input", event)[0], 400)
        self.assertEqual(self.channel.sendall.call_count, 1)

    def test_local_notebooks(self):
        from .notebooks import Notebooks
        self.channel.recv.return_value = b"+"
        with tempfile.TemporaryDirectory() as work:
            self.server.notebooks = Notebooks(Path(work))
            entry = {"name": "Field notes", "template": "graph_1860x2480"}
            self.assertEqual(request(self.server, "/notebooks", entry, origin=None)[0], 403)
            self.assertEqual(request(self.server, "/notebooks"), (200, b"[]"))
            self.assertEqual(request(self.server, "/notebooks", {"id": "../books"})[0], 400)
            self.socket.assert_not_called()
            status, body = request(self.server, "/notebooks", entry)
            self.assertEqual(status, 202)
            saved = json.loads(body)
            self.assertEqual(json.loads(request(self.server, "/notebooks")[1]), [saved])
            self.channel.sendall.assert_called_with(
                f"notebook {saved['id']} graph_1860x2480 Field+notes\n".encode())
            self.channel.recv.return_value = b"-"
            self.assertEqual(request(self.server, "/notebooks", {"id":saved["id"]})[0], 503)

    def test_stream_validation(self):
        for kind, stroke, points in [
            ("press", 0, [0, 0]), ("press", True, [0, 0]), ("move", 1 << 31, [0, 0]),
            ("move", 1, []), ("move", 1, [1, 2, 3]), ("move", 1, [1, 2, 0, -1]),
            ("move", 1, [0, 0] * 33), ("release", 1, [0, 0] * 2), ("cancel", 1, [1, 2])
        ]:
            event = {"kind": kind, "id": stroke, "points": points}
            self.assertEqual(request(self.server, "/input", event)[0], 400)
        self.socket.assert_not_called()

    def test_local_only(self):
        event = {"kind": "tap", "points": [12, 42]}
        for origin in (None, "null", "http://localhost:8766", "https://example.org"):
            self.assertEqual(request(self.server, "/input", event, origin=origin)[0], 403)
        self.assertEqual(request(self.server, "/frame", origin=None, host="example.org:8766")[0], 403)
        self.assertEqual(request(self.server, "/../originals/rootfs.img")[0], 404)
        self.socket.assert_not_called()

    def test_boot_progress_only_returns_known_messages(self):
        with tempfile.TemporaryDirectory() as work:
            self.server.boot_log = Path(work) / "boot.log"
            self.server.boot_log.write_bytes(b"private messages\nLaunching framework (41)\n")
            self.assertEqual(request(self.server, "/stage"), (200, b"Starting the Kindle framework"))
            self.assertEqual(request(self.server, "/frame")[0], 503)
            self.server.boot_log.write_bytes(b"KPP service ready\nMapped APPID:KPP-HOME\n")
            self.assertEqual(request(self.server, "/stage"), (200, b"Opening your offline Library"))
            self.assertEqual(request(self.server, "/frame")[0], 503)
            self.server.boot_log.write_bytes(b"Mapped APPID:KPP-LIBRARY\n")
            self.assertEqual(request(self.server, "/stage"), (200, b"Waiting for the display"))
        self.socket.assert_not_called()

    def test_profile_waits_for_home_and_native_catalog(self):
        self.server.profile = True
        self.assertIn(b'data-mode="profile"', request(self.server, "/")[1])
        self.assertEqual(request(self.server, "/notebooks")[0], 404)
        with tempfile.TemporaryDirectory() as work:
            self.server.boot_log = Path(work) / "boot.log"
            self.server.boot_log.write_bytes(b"KPP service ready\nMapped APPID:KPP-HOME\n")
            self.assertEqual(request(self.server, "/stage"), (200, b"Opening offline Home"))
            self.assertEqual(request(self.server, "/frame")[0], 503)
            self.server.boot_log.write_bytes(b"Offline notebook catalog ready\nMapped APPID:KPP-HOME\n")
            self.assertEqual(request(self.server, "/stage"), (200, b"Waiting for the display"))
        self.socket.assert_not_called()

    def test_invalid_input(self):
        for points in ([], [100], [True, 20], [-1, 0], ["2", 4], [1860, 4], [0, 2480]):
            self.assertEqual(request(self.server, "/input", {"kind": "tap", "points": points})[0], 400)
        self.assertEqual(request(self.server, "/input", {"kind": "other", "points": [0, 0]})[0], 400)
        self.socket.assert_not_called()
