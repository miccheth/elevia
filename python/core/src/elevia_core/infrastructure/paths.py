"""Path helpers shared by infrastructure adapters."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

APP_DIRECTORY_NAME = "Elevia"
"""Directory that holds Elevia's own data."""

DATABASE_FILE_NAME = "elevia.duckdb"
"""Name of the single DuckDB file used for persistence."""


def expand_path(path: str | Path) -> Path:
    """Expand ``~`` without resolving symlinks or requiring the path to exist."""
    return Path(path).expanduser()


def absolute_path(path: str | Path, base: Path | None = None) -> Path:
    """Return an absolute path, resolving relative paths against ``base``."""
    expanded = expand_path(path)
    if expanded.is_absolute():
        return expanded
    return (base or Path.cwd()) / expanded


def default_data_directory(
    *,
    platform: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """Return the per-user directory that stores Elevia's data.

    The location follows platform conventions:

    - macOS: ``~/Library/Application Support/Elevia``.
    - Windows: ``%LOCALAPPDATA%/Elevia``.
    - Other systems: ``$XDG_DATA_HOME/elevia``, falling back to
      ``~/.local/share/elevia``.

    Args:
        platform: Override for ``sys.platform``, used by tests.
        environ: Override for ``os.environ``, used by tests.

    Returns:
        The directory path. It is not created by this function.
    """
    current_platform = sys.platform if platform is None else platform
    env = os.environ if environ is None else environ
    home = Path(env.get("HOME") or Path.home())

    if current_platform == "darwin":
        return home / "Library" / "Application Support" / APP_DIRECTORY_NAME

    if current_platform.startswith("win"):
        local_app_data = env.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else home / "AppData" / "Local"
        return base / APP_DIRECTORY_NAME

    xdg_data_home = env.get("XDG_DATA_HOME")
    base = Path(xdg_data_home) if xdg_data_home else home / ".local" / "share"
    return base / APP_DIRECTORY_NAME.lower()


def default_database_path(
    *,
    platform: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """Return the default DuckDB file used when no path is given."""
    return (
        default_data_directory(platform=platform, environ=environ) / DATABASE_FILE_NAME
    )


__all__ = [
    "APP_DIRECTORY_NAME",
    "DATABASE_FILE_NAME",
    "absolute_path",
    "default_data_directory",
    "default_database_path",
    "expand_path",
]
