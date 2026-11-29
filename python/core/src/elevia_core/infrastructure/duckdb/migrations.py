"""Create and upgrade the DuckDB schema."""

from __future__ import annotations

from pathlib import Path

import duckdb

SCHEMA_VERSION = 1
_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def initialize_schema(
    connection: duckdb.DuckDBPyConnection,
    schema_path: Path | None = None,
) -> None:
    """Create the schema when needed and record its version.

    Args:
        connection: Open DuckDB connection.
        schema_path: Optional alternative schema file, used by tests.
    """
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_meta (
            id INTEGER PRIMARY KEY,
            version INTEGER NOT NULL
        )
        """
    )
    row = connection.execute("SELECT version FROM schema_meta WHERE id = 1").fetchone()
    current_version = 0 if row is None else int(row[0])

    if current_version >= SCHEMA_VERSION:
        return

    schema = (schema_path or _SCHEMA_PATH).read_text(encoding="utf-8")
    connection.execute("BEGIN TRANSACTION")
    try:
        connection.execute(schema)
        connection.execute("DELETE FROM schema_meta WHERE id = 1")
        connection.execute(
            "INSERT INTO schema_meta (id, version) VALUES (1, ?)",
            [SCHEMA_VERSION],
        )
    except Exception:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")


__all__ = ["SCHEMA_VERSION", "initialize_schema"]
