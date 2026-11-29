"""Repository ports used by the application services.

Adapters implement these protocols over a concrete storage engine. The domain
and application layers depend only on the protocols.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    ObjectAttribute,
    ObjectNamespace,
)
from elevia_core.domain.objects import Object
from elevia_core.domain.tags import Branch, Tag, Tagging


class ObjectRepository(Protocol):
    """Read and persist registered objects."""

    def get(self, object_id: UUID) -> Object | None: ...

    def list_all(self) -> Sequence[Object]: ...

    def add(self, obj: Object) -> None: ...

    def save(self, obj: Object) -> None: ...

    def delete(self, object_id: UUID) -> None: ...


class TagRepository(Protocol):
    """Read and persist tag identities."""

    def get(self, tag_id: UUID) -> Tag | None: ...

    def get_by_name(self, name: str) -> Tag | None:
        """Return the tag whose name matches case-insensitively."""
        ...

    def add(self, tag: Tag) -> None: ...

    def save(self, tag: Tag) -> None: ...

    def delete(self, tag_id: UUID) -> None: ...


class BranchRepository(Protocol):
    """Read and persist contextual branches."""

    def get(self, branch_id: UUID) -> Branch | None: ...

    def find_root(self, tag_id: UUID) -> Branch | None: ...

    def find_child(self, parent_id: UUID, tag_id: UUID) -> Branch | None:
        """Return the branch for ``tag_id`` directly under ``parent_id``."""
        ...

    def children_of(self, branch_id: UUID) -> Sequence[Branch]: ...

    def list_for_tag(self, tag_id: UUID) -> Sequence[Branch]: ...

    def list_all(self) -> Sequence[Branch]: ...

    def add(self, branch: Branch) -> None: ...

    def save(self, branch: Branch) -> None: ...

    def delete(self, branch_id: UUID) -> None: ...


class TaggingRepository(Protocol):
    """Read and persist object-to-branch assignments."""

    def get(self, object_id: UUID, branch_id: UUID) -> Tagging | None: ...

    def list_for_object(self, object_id: UUID) -> Sequence[Tagging]: ...

    def list_for_branch(self, branch_id: UUID) -> Sequence[Tagging]: ...

    def add(self, tagging: Tagging) -> None: ...

    def remove(self, object_id: UUID, branch_id: UUID) -> None: ...

    def delete_for_object(self, object_id: UUID) -> None: ...

    def delete_for_branch(self, branch_id: UUID) -> None: ...


class NamespaceRepository(Protocol):
    """Read and persist attribute namespaces."""

    def get(self, namespace_id: UUID) -> AttributeNamespace | None: ...

    def get_by_name(self, name: str) -> AttributeNamespace | None:
        """Return the namespace whose name matches case-insensitively."""
        ...

    def add(self, namespace: AttributeNamespace) -> None: ...

    def save(self, namespace: AttributeNamespace) -> None: ...

    def delete(self, namespace_id: UUID) -> None: ...


class ObjectNamespaceRepository(Protocol):
    """Read and persist namespace assignments to objects."""

    def exists(self, object_id: UUID, namespace_id: UUID) -> bool: ...

    def list_for_namespace(self, namespace_id: UUID) -> Sequence[ObjectNamespace]: ...

    def add(self, assignment: ObjectNamespace) -> None: ...

    def delete_for_object(self, object_id: UUID) -> None: ...

    def delete_for_namespace(self, namespace_id: UUID) -> None: ...


class AttributeDefinitionRepository(Protocol):
    """Read and persist attribute definitions."""

    def get(self, definition_id: UUID) -> AttributeDefinition | None: ...

    def find(self, namespace_id: UUID | None, key: str) -> AttributeDefinition | None:
        """Return the definition for ``key`` in a namespace or among free keys."""
        ...

    def list_for_namespace(
        self, namespace_id: UUID
    ) -> Sequence[AttributeDefinition]: ...

    def add(self, definition: AttributeDefinition) -> None: ...

    def delete(self, definition_id: UUID) -> None: ...


class ObjectAttributeRepository(Protocol):
    """Read and persist attribute values associated with objects."""

    def get(self, object_id: UUID, definition_id: UUID) -> ObjectAttribute | None: ...

    def set(self, attribute: ObjectAttribute) -> None:
        """Insert or replace the value for the object and definition."""
        ...

    def remove(self, object_id: UUID, definition_id: UUID) -> None: ...

    def list_for_definition(self, definition_id: UUID) -> Sequence[ObjectAttribute]: ...

    def list_for_object(self, object_id: UUID) -> Sequence[ObjectAttribute]: ...

    def delete_for_object(self, object_id: UUID) -> None: ...

    def delete_for_definition(self, definition_id: UUID) -> None: ...
