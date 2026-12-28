"""Private host-side storage and a one-way boot inbox for the offline reader."""
import os
from pathlib import Path
import stat
import tempfile

ROOT = Path(__file__).resolve().parent / "local"
DISK_SIZE = 2 * 1024**3
FILE_LIMIT = 32 * 1024**2
BATCH_LIMIT = 64 * 1024**2
BOOK_LIMIT = 128
SAMPLE_NAME = "The Moonlit Library.txt"
SAMPLE = """The Moonlit Library

I

The first time Alma saw the library, it was upside down.

She was lying on her stomach at the end of the pier, fishing a brass key out of the water with a magnet. Between the ripples she saw a row of tall windows, a stone porch and a little round clock. The hands were moving backwards.

Alma sat up. On the opposite shore stood six bare trees and a shed for the ferry ropes. She lay down again. There was the porch. Someone in a blue coat was waving from it.

“Last crossing,” called her father from the wheelhouse. “Have you got the key?”

She held up the magnet. Nothing.

Her father sighed and reached for the spare.

II

All winter Alma helped on the ferry after school. She collected fares, kept the steps clear of ice and wrote the names of the passengers in a red notebook. By February she knew their names without asking. She could tell who was coming down the hill by the sound of their boots.

One Thursday just before closing time, a stranger stepped aboard in a blue coat. His pockets bulged with envelopes. His boots made no sound at all.

“Name?” she asked.

“Otto. I think you have a book of ours.”

She looked down at the red notebook. Her mother had found it in a box of maps when they bought the ferry. The first forty pages were full of names written in a careful, slanting hand. Alma had started on page forty-one.

“I'll need it until we land,” she said.

“Of course. May I sit here?”

They sat on the bench above the engine. A full moon lifted clear of the hill. The water was still enough to read a newspaper in its reflection.

III

Halfway across, the engine stopped.

“Give me a minute,” called her father. There was a clatter of tools below.

Otto leaned over the rail and tapped the water with the tip of his walking stick. A stone step rose beside the boat. Then another. By the time Alma had shut the gate behind them, they were standing on the porch of the library.

Inside, a dozen people were reading by lamplight. A cat slept in the drawer marked Geography. On the nearest shelf stood hundreds of red notebooks, each with a date on its spine.

“A book for every ferry?” she asked.

“A book for every crossing that someone wants to remember.”

Otto took an envelope from his pocket and laid it on the desk. In the careful hand Alma knew so well, someone had written her father's name.

IV

The letter was only a few lines long.

Today a girl in yellow boots came aboard with a paper boat. She asked if I could carry one more passenger. I said I could. She put the boat on the bench beside her and paid me two pennies.

Alma still had the boots in the bottom of her wardrobe. She had forgotten the boat.

“Who wrote this?”

“The old captain. He sent us something every week, right up to the day he sold the ferry.”

Outside, the engine coughed and caught. Otto handed back the notebook and gave her a packet of empty envelopes.

“The post goes out on Thursdays,” he said.

V

Her father was winding in the rope when she climbed back aboard. He pointed to the bench. There, in a small puddle, lay the brass key.

“Where did you find it?” he asked.

Alma looked over the side. The windows were dark. A single light burned on the porch.

“I'll write it down for you,” she said.

That night she sat at the kitchen table until the moon had crossed the whole width of the window. She filled three pages, folded them neatly and wrote the address on the first envelope.

On Thursday she slipped it into the water. It sailed away across the lake, dry as a bone, with a tiny yellow flag flying from its bow.
""".encode("utf-8")


def regular_info(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Expected a regular file without links at {path}")
    return info


def read_regular(path, limit):
    info = regular_info(path)
    # O_NONBLOCK also keeps a FIFO disguised as a book from stalling startup.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        if not os.path.samestat(info, os.fstat(fd)):
            raise ValueError(f"File replaced during import at {path}")
        data = file.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"File exceeds the import limit at {path}")
        return data


class UserStore:
    def __init__(self, root=ROOT):
        self.books = root / "books"
        self.disk = root / "userstore.img"
        self.record = root / "imported.txt"
        for folder in (root, self.books):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not stat.S_ISDIR(folder.lstat().st_mode):
                raise ValueError(f"Expected a directory without symlinks at {folder}")
        self.known = set()
        try:
            self.original = regular_info(self.disk)
        except FileNotFoundError:
            self.new = True
        else:
            self.new = False
            if self.original.st_size != DISK_SIZE:
                raise ValueError(f"Refusing to modify unexpected disk {self.disk}")
            try:
                self.known.update(read_regular(self.record, 1024**2).decode().splitlines())
            except FileNotFoundError:
                pass

    def inbox(self):
        batch = {}
        remaining = BATCH_LIMIT
        for path in self.books.iterdir():
            name = path.name
            if (name.startswith(".") or name in self.known or
                    path.suffix.lower() not in {".txt", ".pdf", ".mobi"}):
                continue
            if not name.isprintable() or "\\" in name or len(name.encode()) > 255:
                raise ValueError(f"Unsupported book filename {name!r}")
            if len(batch) >= BOOK_LIMIT:
                raise ValueError(f"Import at most {BOOK_LIMIT} books per boot")
            data = read_regular(path, min(FILE_LIMIT, remaining))
            batch[name] = data
            remaining -= len(data)
        self.pending = set(batch)
        if self.new:
            batch.setdefault(SAMPLE_NAME, SAMPLE)
        return batch

    def prepare_disk(self):
        # Never authorize formatting based on empty contents or a failed mount.
        if self.new:
            with self.disk.open("xb") as file:
                os.fchmod(file.fileno(), 0o600)
                file.truncate(DISK_SIZE)
        else:
            info = regular_info(self.disk)
            if info.st_size != DISK_SIZE or not os.path.samestat(info, self.original):
                raise ValueError(f"Disk replaced before launch at {self.disk}")

    def acknowledge(self, boot_log):
        # A failed or interrupted copy must be retried on the next boot.
        if not self.pending and not self.new:
            return
        with boot_log.open("rb") as log:
            if not any(line.strip() == b"Lab inbox imported" for line in log):
                return
        with tempfile.NamedTemporaryFile(dir=self.disk.parent, delete=False) as file:
            for name in sorted(self.known | self.pending):
                file.write(name.encode() + b"\n")
        os.replace(file.name, self.record)
