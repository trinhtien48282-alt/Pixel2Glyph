"""Ordered list of media files with a current item."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path


def _natural_key(path: Path) -> list[str | int]:
    """Sort key that puts ``clip2`` before ``clip10``."""
    parts = re.split(r"(\d+)", path.name.lower())
    return [int(part) if index % 2 else part for index, part in enumerate(parts)]


def scan_folder(folder: Path, suffixes: tuple[str, ...]) -> list[Path]:
    """Return the files directly inside ``folder`` that end in one of ``suffixes``.

    Natural name order. Raises OSError when the folder cannot be read.
    """
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in suffixes]
    return sorted(files, key=_natural_key)


class Playlist:
    """Files in play order. ``next`` and ``previous`` stop at the ends (no wrap)."""

    def __init__(self) -> None:
        self._items: list[Path] = []
        self._index = -1

    def __len__(self) -> int:
        return len(self._items)

    @property
    def items(self) -> list[Path]:
        """A copy of the files, in order."""
        return list(self._items)

    @property
    def current(self) -> Path | None:
        """The selected file, or None when the list is empty."""
        return self._items[self._index] if self._items else None

    @property
    def has_next(self) -> bool:
        """True when a file follows the current one."""
        return self._index + 1 < len(self._items)

    @property
    def has_previous(self) -> bool:
        """True when a file precedes the current one."""
        return self._index > 0

    def set(self, paths: Iterable[Path]) -> None:
        """Replace the list and select the first file."""
        self._items = list(paths)
        self._index = 0 if self._items else -1

    def add(self, path: Path) -> None:
        """Append ``path``; it becomes current when the list was empty."""
        self._items.append(path)
        if self._index == -1:
            self._index = 0

    def next(self) -> Path | None:
        """Select and return the next file, or None at the end."""
        if not self.has_next:
            return None
        self._index += 1
        return self._items[self._index]

    def previous(self) -> Path | None:
        """Select and return the previous file, or None at the start."""
        if not self.has_previous:
            return None
        self._index -= 1
        return self._items[self._index]
