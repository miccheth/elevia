"""DuckDB transaction manager."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import duckdb


class DuckDBTransactionManager:
    """Run one DuckDB transaction per context (R65, R66)."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    @contextmanager
    def begin(self) -> Iterator[None]:
        """Begin, commit on success, and roll back on any exception."""
        self._connection.execute("BEGIN TRANSACTION")
        try:
            yield
        except Exception:
            self._connection.execute("ROLLBACK")
            raise
        else:
            self._connection.execute("COMMIT")


__all__ = ["DuckDBTransactionManager"]
