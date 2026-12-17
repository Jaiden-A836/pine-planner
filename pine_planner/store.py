"""What Pine Planner keeps and how it saves it.

It manages "Inventory Log" (Local item quantity and location catalog), stores them as
"Tab-Separated Store" (Compact spreadsheet-friendly local file) and finds them with
"Priority Sorter" (Rank entries by urgency or count).
"""

import json
import os
import tempfile
from pathlib import Path

TITLE_MAX = 95
TAG_MAX = 15
LIST_LIMIT = 62
DATA_FILE = "items.tsv"


class StoreError(Exception):
    """The data file is damaged or a value is not acceptable."""


def clean(text, limit):
    """Collapse control characters and repeated spaces, then cut to `limit`."""
    spaced = "".join(" " if not c.isprintable() else c for c in text)
    return " ".join(spaced.split())[:limit].rstrip()


NOUN = "item"
PRIORITY_LABEL = "quantity"
DEFAULT_TAG = "storage"
DEFAULT_PRIORITY = 1
MAX_PRIORITY = 9999


def describe(item):
    """One line of text for an entry."""
    return f"#{item.id} {item.title} x{item.priority} @ {item.tag}"



class Item:
    """One entry of the list."""

    def __init__(self, id, title, tag, priority):
        self.id, self.title, self.tag, self.priority = id, title, tag, priority

    @classmethod
    def new(cls, id, title, tag, priority):
        """Build a checked entry; an empty tag becomes the default tag."""
        title = clean(title, TITLE_MAX)
        if not title:
            raise StoreError("the title must not be empty")
        if not 0 <= priority <= MAX_PRIORITY:
            raise StoreError(f"{PRIORITY_LABEL} must be between 0 and {MAX_PRIORITY}")
        tag = clean(tag.lstrip("#"), TAG_MAX) or DEFAULT_TAG
        return cls(id, title, tag, priority)


def _escape(text):
    return text.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def _unescape(text):
    out, chars = [], iter(text)
    for char in chars:
        if char != "\\":
            out.append(char)
            continue
        nxt = next(chars, "\\")
        out.append({"t": "\t", "n": "\n"}.get(nxt, nxt))
    return "".join(out)


def encode(items):
    """One tab-separated row per entry: id, priority, tag, title."""
    return "".join(f"{i.id}\t{i.priority}\t{_escape(i.tag)}\t{_escape(i.title)}\n" for i in items)


def decode(text):
    items = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        columns = line.split("\t")
        try:
            if len(columns) != 4:
                raise ValueError
            items.append(Item.new(int(columns[0]), _unescape(columns[3]), _unescape(columns[2]), int(columns[1])))
        except (ValueError, StoreError):
            raise StoreError(f"line {number} is not a valid row") from None
    return items



QUERY_HELP = "list entries at or above a minimum value, highest first (default 0)"
SMOKE_ARG = "1"


def query(items, arg):
    """Entries whose value is at least `arg` (a number, default 0), highest value
    first and oldest first among equals."""
    try:
        minimum = int(arg.strip())
    except ValueError:
        minimum = 0
    return sorted((i for i in items if i.priority >= minimum), key=lambda i: (-i.priority, i.id))



class Store:
    """The list on disk, one file inside a data folder."""

    def __init__(self, folder):
        self.path = Path(folder) / DATA_FILE

    def load(self):
        """All entries; an empty list when nothing was saved yet."""
        if not self.path.exists():
            return []
        return decode(self.path.read_text(encoding="utf-8"))

    def save(self, items):
        """Write the list in one step, so a crash never leaves half a file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=self.path.parent)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(encode(items))
        os.replace(name, self.path)

    def add(self, title, tag="", priority=None):
        """Add an entry and return it."""
        items = self.load()
        priority = DEFAULT_PRIORITY if priority is None else priority
        item = Item.new(max((i.id for i in items), default=0) + 1, title, tag, priority)
        self.save([*items, item])
        return item

    def remove(self, item_id):
        """Remove an entry by number; return whether it existed."""
        items = self.load()
        kept = [i for i in items if i.id != item_id]
        if len(kept) == len(items):
            return False
        self.save(kept)
        return True

    def find(self, arg):
        """Entries matching `arg` using this tool's query."""
        return query(self.load(), arg)
