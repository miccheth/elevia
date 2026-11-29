"""Local filesystem adapter for external files."""

from __future__ import annotations

from pathlib import Path

from elevia_core.infrastructure.paths import expand_path


class LocalFileSystem:
    """Inspect files in the local filesystem."""

    def file_exists(self, path: Path) -> bool:
        """Whether the path exists and can be inspected."""
        try:
            return expand_path(path).exists()
        except OSError:
            return False

    def is_regular_file(self, path: Path) -> bool:
        """Whether the path is a regular file."""
        try:
            return expand_path(path).is_file()
        except OSError:
            return False


__all__ = ["LocalFileSystem"]
