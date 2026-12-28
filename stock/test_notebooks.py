"""Notebook index and serial dispatch tests without a VM."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid

from . import notebooks


class NotebookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "local"
        self.index = notebooks.Notebooks(self.root)
        self.display = Mock()
        self.display.request.return_value = True
        self.create = {"name": "  Field Notes - 12  ", "template": "plain"}

    def test_create_and_reopen(self):
        self.assertEqual(self.index.list(), [])
        created = self.index.launch(self.create, self.display)
        key = uuid.UUID(created["id"])
        self.assertEqual(key.version, 4)
        self.assertEqual(created, {"id": str(key), "name": "Field Notes - 12", "template": "plain"})
        self.display.request.assert_called_once_with("notebook", str(key), "plain", "Field+Notes+-+12")
        restored = notebooks.Notebooks(self.root)
        self.display.reset_mock()
        self.assertEqual(restored.launch({"id": str(key)}, self.display), created)
        self.display.request.assert_called_once_with("notebook", str(key), "plain", "Field+Notes+-+12")
        self.assertEqual(restored.list(), [created])

    def test_failed_launch_records_id_before_sending(self):
        def disconnected(command, key, template, name):
            self.assertEqual(self.index.list()[0]["id"], key)
            raise OSError("Disconnected")

        self.display.request.side_effect = disconnected
        with self.assertRaises(OSError):
            self.index.launch(self.create, self.display)
        self.display.request.assert_called_once()
        item, = notebooks.Notebooks(self.root).list()
        self.display.request.side_effect = None
        for reply in (False, None, 1, True):
            self.display.reset_mock()
            self.display.request.return_value = reply
            if reply is True:
                self.assertEqual(self.index.launch({"id": item["id"]}, self.display), item)
            else:
                with self.assertRaises(OSError):
                    self.index.launch({"id": item["id"]}, self.display)
            self.display.request.assert_called_once()
        self.assertEqual(self.index.list(), [item])

    def test_rejects_malformed_requests_and_unknown_ids(self):
        requests = [None, [], {}, "x", {"id": str(uuid.uuid4())}, {"id": []},
                    {"name": "Hi"}, {**self.create, "id": str(uuid.uuid4())},
                    {**self.create, "template": []}, {**self.create, "template": "bad\ncommand"}]
        for name in (None, False, [], " ", "", "X" * 37, "Hi+", "A\tB", "Café", "../", "Hi\nframe"):
            requests.append({**self.create, "name": name})
        for payload in requests:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.index.launch(payload, self.display)
        self.display.request.assert_not_called()
        self.assertEqual(self.index.list(), [])

    def test_rejects_invalid_registry_without_overwriting(self):
        item = {"id": "c0a64007-3df0-44bb-b6b0-2485b942c242", "name": "Sketch", "template": "plain"}
        path = self.root / "notebooks.json"
        for index in ("[", "{}", json.dumps([item, item]),
                      json.dumps([{**item, "id": str(uuid.UUID(int=0))}]),
                      json.dumps([{**item, "id": item["id"].upper()}]),
                      json.dumps([{**item, "name": "Hi\nframe"}])):
            path.write_text(index)
            with self.assertRaises(OSError):
                self.index.launch(self.create, self.display)
            self.assertEqual(path.read_text(), index)
        self.display.request.assert_not_called()

    def test_failed_atomic_write_leaves_previous_index(self):
        created = self.index.launch(self.create, self.display)
        self.display.reset_mock()
        with patch.object(notebooks.os, "replace", side_effect=OSError()), self.assertRaises(OSError):
            self.index.launch(self.create, self.display)
        self.display.request.assert_not_called()
        self.assertEqual(self.index.list(), [created])
        self.assertEqual(list(self.root.iterdir()), [self.root / "notebooks.json"])

    def test_concurrent_creates_keep_all_templates(self):
        def create(template):
            return self.index.launch({"name": "N" * 36, "template": template}, self.display)

        templates = ("plain", "medium_rule_1860x2480", "graph_1860x2480", "dotted_1860x2480")
        with ThreadPoolExecutor(max_workers=4) as pool:
            created = list(pool.map(create, templates))
        self.assertEqual(len({item["id"] for item in created}), 4)
        self.assertCountEqual(self.index.list(), created)
