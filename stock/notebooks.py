"""Local notebook metadata. Pages and strokes stay in the virtual user disk."""
import json
import os
import re
import tempfile
import threading
import uuid

from .local import read_regular

TEMPLATES = ("medium_rule_1860x2480", "graph_1860x2480", "dotted_1860x2480", "plain")
INDEX_LIMIT = 1024**2
_lock = threading.Lock()


def _validate(name, template):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9 -]{1,36}", name.strip(" ")):
        raise ValueError("Use 1–36 letters A–Z, digits, spaces or hyphens for the notebook name.")
    if template not in TEMPLATES:
        raise ValueError("Choose a supported notebook template.")
    return name.strip(" ")


class Notebooks:
    def __init__(self, root):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink():
            raise OSError("The notebook folder cannot be a symbolic link.")
        self.path = root / "notebooks.json"

    def _read(self):
        # Revalidate the local index before using any field in a serial command.
        try:
            items = json.loads(read_regular(self.path, INDEX_LIMIT))
            if not isinstance(items, list):
                raise ValueError()
            seen = set()
            for item in items:
                if not isinstance(item, dict) or item.keys() != {"id", "name", "template"}:
                    raise ValueError()
                key = item["id"]
                if not isinstance(key, str) or key in seen:
                    raise ValueError()
                parsed = uuid.UUID(key)
                if parsed.version != 4 or str(parsed) != key:
                    raise ValueError()
                if _validate(item["name"], item["template"]) != item["name"]:
                    raise ValueError()
                seen.add(key)
            return items
        except FileNotFoundError:
            return []
        except (ValueError, RecursionError) as error:
            raise OSError("Cannot read the notebook index.") from error

    def _write(self, items):
        data = json.dumps(items, indent=2).encode("ascii")
        if len(data) > INDEX_LIMIT:
            raise OSError("The notebook index is full.")
        tmp = tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False)
        try:
            with tmp:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name, self.path)
        except BaseException:
            os.unlink(tmp.name)
            raise

    def list(self):
        with _lock:
            return self._read()

    def launch(self, payload, display):
        if not isinstance(payload, dict):
            raise ValueError("Invalid notebook request.")
        if payload.keys() == {"name", "template"}:
            name = _validate(payload["name"], payload["template"])
            item = {"id": str(uuid.uuid4()), "name": name, "template": payload["template"]}
            # Record the ID before contacting the guest. If a reply is lost,
            # opening this entry again will use the same notebook on disk.
            with _lock:
                self._write([*self._read(), item])
        elif payload.keys() == {"id"}:
            item = next((row for row in self.list() if row["id"] == payload["id"]), None)
            if item is None:
                raise ValueError("Notebook not found.")
        else:
            raise ValueError("Invalid notebook request.")
        reply = display.request("notebook", item["id"], item["template"], item["name"].replace(" ", "+"))
        if reply is not True:
            raise OSError("The reader did not acknowledge the notebook request.")
        return item
