"""Seed the built-in Untagged tag and its root branch (R13)."""

from __future__ import annotations

from uuid import uuid4

import duckdb

from elevia_core.domain.tags import UNTAGGED_TAG_NAME


def seed_untagged(connection: duckdb.DuckDBPyConnection) -> None:
    """Ensure the system tag and its root branch exist.

    Existing rows are left untouched, so calling this function repeatedly is
    safe.
    """
    row = connection.execute(
        "SELECT id FROM tags WHERE lower(name) = lower(?)",
        [UNTAGGED_TAG_NAME],
    ).fetchone()

    if row is None:
        tag_id = uuid4()
        connection.execute(
            "INSERT INTO tags (id, name, is_system) VALUES (?, ?, ?)",
            [tag_id, UNTAGGED_TAG_NAME, True],
        )
    else:
        tag_id = row[0]
        connection.execute(
            "UPDATE tags SET is_system = TRUE WHERE id = ?",
            [tag_id],
        )

    root = connection.execute(
        "SELECT id FROM branches WHERE tag_id = ? AND parent_id IS NULL",
        [tag_id],
    ).fetchone()
    if root is None:
        connection.execute(
            "INSERT INTO branches (id, tag_id, parent_id) VALUES (?, ?, NULL)",
            [uuid4(), tag_id],
        )


__all__ = ["seed_untagged"]
