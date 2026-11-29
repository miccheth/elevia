"""DuckDB connection lifecycle."""

from __future__ import annotations

from pathlib import Path

import duckdb

from elevia_core.infrastructure.duckdb.migrations import initialize_schema
from elevia_core.infrastructure.duckdb.seed import seed_untagged


class DuckDBDatabase:
    """Own a DuckDB connection and initialize its schema and seed."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self._path = Path(path)
        target = ":memory:"
        if path != ":memory:":
            resolved = self._path.expanduser()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            target = str(resolved)
        self._connection = duckdb.connect(target)
        try:
            initialize_schema(self._connection)
            seed_untagged(self._connection)
        except Exception:
            self._connection.close()
            raise

    @property
    def path(self) -> Path:
        """File backing the database, or ``Path(':memory:')``."""
        return self._path

    @property
    def connection(self) -> duckdb.DuckDBPyConnection:
        """The open connection used by adapters."""
        return self._connection

    def close(self) -> None:
        """Close the connection. Calling it twice is safe."""
        self._connection.close()


__all__ = ["DuckDBDatabase"]
