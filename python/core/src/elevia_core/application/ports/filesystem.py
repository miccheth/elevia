"""Port for inspecting external files."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class FileSystem(Protocol):
    """Inspect files outside Elevia's storage."""

    def file_exists(self, path: Path) -> bool: ...

    def is_regular_file(self, path: Path) -> bool: ...
