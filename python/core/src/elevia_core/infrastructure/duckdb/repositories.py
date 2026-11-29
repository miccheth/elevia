"""DuckDB repository adapters."""

from __future__ import annotations

import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb

from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    AttributeType,
    AttributeValue,
    ObjectAttribute,
    ObjectNamespace,
    PrimitiveValue,
)
from elevia_core.domain.objects import Object, OSFileObject
from elevia_core.domain.tags import Branch, Tag, Tagging

_DECIMAL_KEY = "$decimal"


def encode_value(value: AttributeValue | PrimitiveValue) -> str:
    """Encode an attribute value as JSON, preserving decimals."""
    return json.dumps(_encode_part(value))


def decode_value(raw: Any) -> AttributeValue | None:
    """Decode a JSON attribute value produced by :func:`encode_value`."""
    if raw is None:
        return None
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    return _decode_part(parsed)


def _encode_part(value: Any) -> Any:
    if isinstance(value, Decimal):
        return {_DECIMAL_KEY: str(value)}
    if isinstance(value, (tuple, list)):
        return [_encode_part(item) for item in value]
    return value


def _decode_part(value: Any) -> Any:
    if isinstance(value, dict) and set(value) == {_DECIMAL_KEY}:
        return Decimal(value[_DECIMAL_KEY])
    if isinstance(value, list):
        return tuple(_decode_part(item) for item in value)
    return value


def _object_from_row(row: tuple[Any, ...]) -> Object:
    object_id, name, kind, path, is_available = row
    if kind == "os_file":
        return OSFileObject(
            name=name,
            path=Path(path),
            is_available=bool(is_available),
            id=object_id,
        )
    return Object(name=name, id=object_id)


def _tag_from_row(row: tuple[Any, ...]) -> Tag:
    tag_id, name, is_system = row
    return Tag(name=name, id=tag_id, is_system=bool(is_system))


def _branch_from_row(row: tuple[Any, ...]) -> Branch:
    branch_id, tag_id, parent_id = row
    return Branch(tag_id=tag_id, id=branch_id, parent_id=parent_id)


def _namespace_from_row(row: tuple[Any, ...]) -> AttributeNamespace:
    namespace_id, name = row
    return AttributeNamespace(name=name, id=namespace_id)


def _definition_from_row(row: tuple[Any, ...]) -> AttributeDefinition:
    (
        definition_id,
        key,
        value_type,
        namespace_id,
        element_type,
        enum_value_type,
        allowed_values,
    ) = row
    decoded = decode_value(allowed_values) or ()
    return AttributeDefinition(
        key=key,
        value_type=AttributeType(value_type),
        id=definition_id,
        namespace_id=namespace_id,
        element_type=AttributeType(element_type) if element_type else None,
        enum_value_type=AttributeType(enum_value_type) if enum_value_type else None,
        allowed_values=tuple(decoded),
    )


def _attribute_from_row(row: tuple[Any, ...]) -> ObjectAttribute:
    object_id, definition_id, value_json = row
    value = decode_value(value_json)
    return ObjectAttribute(
        object_id=object_id,
        definition_id=definition_id,
        value=value,
    )


class DuckDBObjectRepository:
    """Persist objects and their registered file references."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, object_id: UUID) -> Object | None:
        row = self._connection.execute(
            "SELECT id, name, kind, path, is_available FROM objects WHERE id = ?",
            [object_id],
        ).fetchone()
        return None if row is None else _object_from_row(row)

    def list_all(self) -> Sequence[Object]:
        rows = self._connection.execute(
            "SELECT id, name, kind, path, is_available FROM objects ORDER BY name, id"
        ).fetchall()
        return [_object_from_row(row) for row in rows]

    def add(self, obj: Object) -> None:
        self._connection.execute(
            "INSERT INTO objects (id, name, kind, path, is_available) "
            "VALUES (?, ?, ?, ?, ?)",
            self._values(obj),
        )

    def save(self, obj: Object) -> None:
        self._connection.execute(
            "UPDATE objects SET name = ?, kind = ?, path = ?, is_available = ? "
            "WHERE id = ?",
            [obj.name, *self._values(obj)[2:], obj.id],
        )

    def delete(self, object_id: UUID) -> None:
        self._connection.execute("DELETE FROM objects WHERE id = ?", [object_id])

    def _values(self, obj: Object) -> list[Any]:
        if isinstance(obj, OSFileObject):
            return [obj.id, obj.name, "os_file", str(obj.path), obj.is_available]
        return [obj.id, obj.name, "object", None, None]


class DuckDBTagRepository:
    """Persist tag identities."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, tag_id: UUID) -> Tag | None:
        row = self._connection.execute(
            "SELECT id, name, is_system FROM tags WHERE id = ?",
            [tag_id],
        ).fetchone()
        return None if row is None else _tag_from_row(row)

    def get_by_name(self, name: str) -> Tag | None:
        row = self._connection.execute(
            "SELECT id, name, is_system FROM tags WHERE lower(name) = lower(?)",
            [name],
        ).fetchone()
        return None if row is None else _tag_from_row(row)

    def add(self, tag: Tag) -> None:
        self._connection.execute(
            "INSERT INTO tags (id, name, is_system) VALUES (?, ?, ?)",
            [tag.id, tag.name, tag.is_system],
        )

    def save(self, tag: Tag) -> None:
        self._connection.execute(
            "UPDATE tags SET name = ?, is_system = ? WHERE id = ?",
            [tag.name, tag.is_system, tag.id],
        )

    def delete(self, tag_id: UUID) -> None:
        self._connection.execute("DELETE FROM tags WHERE id = ?", [tag_id])


class DuckDBBranchRepository:
    """Persist contextual branches."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, branch_id: UUID) -> Branch | None:
        row = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches WHERE id = ?",
            [branch_id],
        ).fetchone()
        return None if row is None else _branch_from_row(row)

    def find_root(self, tag_id: UUID) -> Branch | None:
        row = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches "
            "WHERE tag_id = ? AND parent_id IS NULL",
            [tag_id],
        ).fetchone()
        return None if row is None else _branch_from_row(row)

    def find_child(self, parent_id: UUID, tag_id: UUID) -> Branch | None:
        row = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches "
            "WHERE parent_id = ? AND tag_id = ?",
            [parent_id, tag_id],
        ).fetchone()
        return None if row is None else _branch_from_row(row)

    def children_of(self, branch_id: UUID) -> Sequence[Branch]:
        rows = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches "
            "WHERE parent_id = ? ORDER BY id",
            [branch_id],
        ).fetchall()
        return [_branch_from_row(row) for row in rows]

    def list_for_tag(self, tag_id: UUID) -> Sequence[Branch]:
        rows = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches WHERE tag_id = ? ORDER BY id",
            [tag_id],
        ).fetchall()
        return [_branch_from_row(row) for row in rows]

    def list_all(self) -> Sequence[Branch]:
        rows = self._connection.execute(
            "SELECT id, tag_id, parent_id FROM branches ORDER BY id"
        ).fetchall()
        return [_branch_from_row(row) for row in rows]

    def add(self, branch: Branch) -> None:
        self._connection.execute(
            "INSERT INTO branches (id, tag_id, parent_id) VALUES (?, ?, ?)",
            [branch.id, branch.tag_id, branch.parent_id],
        )

    def save(self, branch: Branch) -> None:
        self._connection.execute(
            "UPDATE branches SET tag_id = ?, parent_id = ? WHERE id = ?",
            [branch.tag_id, branch.parent_id, branch.id],
        )

    def delete(self, branch_id: UUID) -> None:
        self._connection.execute("DELETE FROM branches WHERE id = ?", [branch_id])


class DuckDBTaggingRepository:
    """Persist object-to-branch assignments."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, object_id: UUID, branch_id: UUID) -> Tagging | None:
        row = self._connection.execute(
            "SELECT object_id, branch_id FROM taggings "
            "WHERE object_id = ? AND branch_id = ?",
            [object_id, branch_id],
        ).fetchone()
        return None if row is None else Tagging(object_id=row[0], branch_id=row[1])

    def list_for_object(self, object_id: UUID) -> Sequence[Tagging]:
        rows = self._connection.execute(
            "SELECT object_id, branch_id FROM taggings WHERE object_id = ?",
            [object_id],
        ).fetchall()
        return [Tagging(object_id=row[0], branch_id=row[1]) for row in rows]

    def list_for_branch(self, branch_id: UUID) -> Sequence[Tagging]:
        rows = self._connection.execute(
            "SELECT object_id, branch_id FROM taggings WHERE branch_id = ?",
            [branch_id],
        ).fetchall()
        return [Tagging(object_id=row[0], branch_id=row[1]) for row in rows]

    def add(self, tagging: Tagging) -> None:
        self._connection.execute(
            "INSERT INTO taggings (object_id, branch_id) VALUES (?, ?)",
            [tagging.object_id, tagging.branch_id],
        )

    def remove(self, object_id: UUID, branch_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM taggings WHERE object_id = ? AND branch_id = ?",
            [object_id, branch_id],
        )

    def delete_for_object(self, object_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM taggings WHERE object_id = ?", [object_id]
        )

    def delete_for_branch(self, branch_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM taggings WHERE branch_id = ?", [branch_id]
        )


class DuckDBNamespaceRepository:
    """Persist attribute namespaces."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, namespace_id: UUID) -> AttributeNamespace | None:
        row = self._connection.execute(
            "SELECT id, name FROM namespaces WHERE id = ?",
            [namespace_id],
        ).fetchone()
        return None if row is None else _namespace_from_row(row)

    def get_by_name(self, name: str) -> AttributeNamespace | None:
        row = self._connection.execute(
            "SELECT id, name FROM namespaces WHERE lower(name) = lower(?)",
            [name],
        ).fetchone()
        return None if row is None else _namespace_from_row(row)

    def add(self, namespace: AttributeNamespace) -> None:
        self._connection.execute(
            "INSERT INTO namespaces (id, name) VALUES (?, ?)",
            [namespace.id, namespace.name],
        )

    def save(self, namespace: AttributeNamespace) -> None:
        self._connection.execute(
            "UPDATE namespaces SET name = ? WHERE id = ?",
            [namespace.name, namespace.id],
        )

    def delete(self, namespace_id: UUID) -> None:
        self._connection.execute("DELETE FROM namespaces WHERE id = ?", [namespace_id])


class DuckDBObjectNamespaceRepository:
    """Persist namespace assignments to objects."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def exists(self, object_id: UUID, namespace_id: UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM object_namespaces WHERE object_id = ? AND namespace_id = ?",
            [object_id, namespace_id],
        ).fetchone()
        return row is not None

    def list_for_namespace(self, namespace_id: UUID) -> Sequence[ObjectNamespace]:
        rows = self._connection.execute(
            "SELECT object_id, namespace_id FROM object_namespaces "
            "WHERE namespace_id = ?",
            [namespace_id],
        ).fetchall()
        return [ObjectNamespace(object_id=row[0], namespace_id=row[1]) for row in rows]

    def add(self, assignment: ObjectNamespace) -> None:
        self._connection.execute(
            "INSERT INTO object_namespaces (object_id, namespace_id) VALUES (?, ?)",
            [assignment.object_id, assignment.namespace_id],
        )

    def delete_for_object(self, object_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM object_namespaces WHERE object_id = ?", [object_id]
        )

    def delete_for_namespace(self, namespace_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM object_namespaces WHERE namespace_id = ?",
            [namespace_id],
        )


class DuckDBAttributeDefinitionRepository:
    """Persist attribute definitions."""

    _COLUMNS = (
        "id, key, value_type, namespace_id, element_type, "
        "enum_value_type, allowed_values"
    )

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, definition_id: UUID) -> AttributeDefinition | None:
        row = self._connection.execute(
            f"SELECT {self._COLUMNS} FROM attribute_definitions WHERE id = ?",
            [definition_id],
        ).fetchone()
        return None if row is None else _definition_from_row(row)

    def find(self, namespace_id: UUID | None, key: str) -> AttributeDefinition | None:
        if namespace_id is None:
            row = self._connection.execute(
                f"SELECT {self._COLUMNS} FROM attribute_definitions "
                "WHERE namespace_id IS NULL AND lower(key) = lower(?)",
                [key],
            ).fetchone()
        else:
            row = self._connection.execute(
                f"SELECT {self._COLUMNS} FROM attribute_definitions "
                "WHERE namespace_id = ? AND lower(key) = lower(?)",
                [namespace_id, key],
            ).fetchone()
        return None if row is None else _definition_from_row(row)

    def list_for_namespace(self, namespace_id: UUID) -> Sequence[AttributeDefinition]:
        rows = self._connection.execute(
            f"SELECT {self._COLUMNS} FROM attribute_definitions "
            "WHERE namespace_id = ? ORDER BY key",
            [namespace_id],
        ).fetchall()
        return [_definition_from_row(row) for row in rows]

    def add(self, definition: AttributeDefinition) -> None:
        self._connection.execute(
            "INSERT INTO attribute_definitions "
            "(id, key, value_type, namespace_id, element_type, "
            "enum_value_type, allowed_values) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                definition.id,
                definition.key,
                str(definition.value_type),
                definition.namespace_id,
                str(definition.element_type) if definition.element_type else None,
                str(definition.enum_value_type) if definition.enum_value_type else None,
                encode_value(definition.allowed_values),
            ],
        )

    def delete(self, definition_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM attribute_definitions WHERE id = ?",
            [definition_id],
        )


class DuckDBObjectAttributeRepository:
    """Persist attribute values associated with objects."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._connection = connection

    def get(self, object_id: UUID, definition_id: UUID) -> ObjectAttribute | None:
        row = self._connection.execute(
            "SELECT object_id, definition_id, value_json "
            "FROM object_attributes "
            "WHERE object_id = ? AND definition_id = ?",
            [object_id, definition_id],
        ).fetchone()
        return None if row is None else _attribute_from_row(row)

    def list_for_definition(self, definition_id: UUID) -> Sequence[ObjectAttribute]:
        rows = self._connection.execute(
            "SELECT object_id, definition_id, value_json "
            "FROM object_attributes WHERE definition_id = ?",
            [definition_id],
        ).fetchall()
        return [_attribute_from_row(row) for row in rows]

    def list_for_object(self, object_id: UUID) -> Sequence[ObjectAttribute]:
        rows = self._connection.execute(
            "SELECT object_id, definition_id, value_json "
            "FROM object_attributes WHERE object_id = ?",
            [object_id],
        ).fetchall()
        return [_attribute_from_row(row) for row in rows]

    def set(self, attribute: ObjectAttribute) -> None:
        self._connection.execute(
            "INSERT INTO object_attributes (object_id, definition_id, value_json) "
            "VALUES (?, ?, ?) "
            "ON CONFLICT (object_id, definition_id) DO UPDATE "
            "SET value_json = excluded.value_json",
            [
                attribute.object_id,
                attribute.definition_id,
                encode_value(attribute.value)
                if attribute.value is not None
                else "null",
            ],
        )

    def remove(self, object_id: UUID, definition_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM object_attributes WHERE object_id = ? AND definition_id = ?",
            [object_id, definition_id],
        )

    def delete_for_object(self, object_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM object_attributes WHERE object_id = ?", [object_id]
        )

    def delete_for_definition(self, definition_id: UUID) -> None:
        self._connection.execute(
            "DELETE FROM object_attributes WHERE definition_id = ?",
            [definition_id],
        )


__all__ = [
    "DuckDBAttributeDefinitionRepository",
    "DuckDBBranchRepository",
    "DuckDBNamespaceRepository",
    "DuckDBObjectAttributeRepository",
    "DuckDBObjectNamespaceRepository",
    "DuckDBObjectRepository",
    "DuckDBTagRepository",
    "DuckDBTaggingRepository",
    "decode_value",
    "encode_value",
]
