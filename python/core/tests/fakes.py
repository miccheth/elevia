"""In-memory adapters used by the application tests."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    ObjectAttribute,
    ObjectNamespace,
)
from elevia_core.domain.objects import Object
from elevia_core.domain.tags import Branch, Tag, Tagging


@dataclass
class InMemoryStore:
    """Shared state behind the in-memory repositories."""

    objects: dict[UUID, Object] = field(default_factory=dict)
    tags: dict[UUID, Tag] = field(default_factory=dict)
    branches: dict[UUID, Branch] = field(default_factory=dict)
    taggings: dict[tuple[UUID, UUID], Tagging] = field(default_factory=dict)
    namespaces: dict[UUID, AttributeNamespace] = field(default_factory=dict)
    object_namespaces: set[tuple[UUID, UUID]] = field(default_factory=set)
    definitions: dict[UUID, AttributeDefinition] = field(default_factory=dict)
    object_attributes: dict[tuple[UUID, UUID], ObjectAttribute] = field(
        default_factory=dict
    )


class InMemoryObjects:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, object_id: UUID) -> Object | None:
        return self._store.objects.get(object_id)

    def list_all(self) -> Sequence[Object]:
        return list(self._store.objects.values())

    def add(self, obj: Object) -> None:
        self._store.objects[obj.id] = obj

    def save(self, obj: Object) -> None:
        self._store.objects[obj.id] = obj

    def delete(self, object_id: UUID) -> None:
        self._store.objects.pop(object_id, None)


class InMemoryTags:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, tag_id: UUID) -> Tag | None:
        return self._store.tags.get(tag_id)

    def get_by_name(self, name: str) -> Tag | None:
        folded = name.casefold()
        return next(
            (tag for tag in self._store.tags.values() if tag.name.casefold() == folded),
            None,
        )

    def add(self, tag: Tag) -> None:
        self._store.tags[tag.id] = tag

    def save(self, tag: Tag) -> None:
        self._store.tags[tag.id] = tag

    def delete(self, tag_id: UUID) -> None:
        self._store.tags.pop(tag_id, None)


class InMemoryBranches:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, branch_id: UUID) -> Branch | None:
        return self._store.branches.get(branch_id)

    def find_root(self, tag_id: UUID) -> Branch | None:
        return next(
            (
                branch
                for branch in self._store.branches.values()
                if branch.tag_id == tag_id and branch.is_root
            ),
            None,
        )

    def find_child(self, parent_id: UUID, tag_id: UUID) -> Branch | None:
        return next(
            (
                branch
                for branch in self._store.branches.values()
                if branch.parent_id == parent_id and branch.tag_id == tag_id
            ),
            None,
        )

    def children_of(self, branch_id: UUID) -> Sequence[Branch]:
        return [
            branch
            for branch in self._store.branches.values()
            if branch.parent_id == branch_id
        ]

    def list_for_tag(self, tag_id: UUID) -> Sequence[Branch]:
        return [
            branch
            for branch in self._store.branches.values()
            if branch.tag_id == tag_id
        ]

    def list_all(self) -> Sequence[Branch]:
        return list(self._store.branches.values())

    def add(self, branch: Branch) -> None:
        self._store.branches[branch.id] = branch

    def save(self, branch: Branch) -> None:
        self._store.branches[branch.id] = branch

    def delete(self, branch_id: UUID) -> None:
        self._store.branches.pop(branch_id, None)


class InMemoryTaggings:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, object_id: UUID, branch_id: UUID) -> Tagging | None:
        return self._store.taggings.get((object_id, branch_id))

    def list_for_object(self, object_id: UUID) -> Sequence[Tagging]:
        return [
            tagging
            for (stored_object, _), tagging in self._store.taggings.items()
            if stored_object == object_id
        ]

    def list_for_branch(self, branch_id: UUID) -> Sequence[Tagging]:
        return [
            tagging
            for (_, stored_branch), tagging in self._store.taggings.items()
            if stored_branch == branch_id
        ]

    def add(self, tagging: Tagging) -> None:
        self._store.taggings[(tagging.object_id, tagging.branch_id)] = tagging

    def remove(self, object_id: UUID, branch_id: UUID) -> None:
        self._store.taggings.pop((object_id, branch_id), None)

    def delete_for_object(self, object_id: UUID) -> None:
        for key in [key for key in self._store.taggings if key[0] == object_id]:
            del self._store.taggings[key]

    def delete_for_branch(self, branch_id: UUID) -> None:
        for key in [key for key in self._store.taggings if key[1] == branch_id]:
            del self._store.taggings[key]


class InMemoryNamespaces:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, namespace_id: UUID) -> AttributeNamespace | None:
        return self._store.namespaces.get(namespace_id)

    def get_by_name(self, name: str) -> AttributeNamespace | None:
        folded = name.casefold()
        return next(
            (
                namespace
                for namespace in self._store.namespaces.values()
                if namespace.name.casefold() == folded
            ),
            None,
        )

    def add(self, namespace: AttributeNamespace) -> None:
        self._store.namespaces[namespace.id] = namespace

    def save(self, namespace: AttributeNamespace) -> None:
        self._store.namespaces[namespace.id] = namespace

    def delete(self, namespace_id: UUID) -> None:
        self._store.namespaces.pop(namespace_id, None)


class InMemoryObjectNamespaces:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def exists(self, object_id: UUID, namespace_id: UUID) -> bool:
        return (object_id, namespace_id) in self._store.object_namespaces

    def list_for_namespace(self, namespace_id: UUID) -> Sequence[ObjectNamespace]:
        return [
            ObjectNamespace(object_id=object_id, namespace_id=stored_namespace)
            for object_id, stored_namespace in self._store.object_namespaces
            if stored_namespace == namespace_id
        ]

    def add(self, assignment: ObjectNamespace) -> None:
        self._store.object_namespaces.add(
            (assignment.object_id, assignment.namespace_id)
        )

    def delete_for_object(self, object_id: UUID) -> None:
        for key in [
            key for key in self._store.object_namespaces if key[0] == object_id
        ]:
            self._store.object_namespaces.discard(key)

    def delete_for_namespace(self, namespace_id: UUID) -> None:
        for key in [
            key for key in self._store.object_namespaces if key[1] == namespace_id
        ]:
            self._store.object_namespaces.discard(key)


class InMemoryDefinitions:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, definition_id: UUID) -> AttributeDefinition | None:
        return self._store.definitions.get(definition_id)

    def find(self, namespace_id: UUID | None, key: str) -> AttributeDefinition | None:
        folded = key.casefold()
        return next(
            (
                definition
                for definition in self._store.definitions.values()
                if definition.namespace_id == namespace_id
                and definition.key.casefold() == folded
            ),
            None,
        )

    def list_for_namespace(self, namespace_id: UUID) -> Sequence[AttributeDefinition]:
        return [
            definition
            for definition in self._store.definitions.values()
            if definition.namespace_id == namespace_id
        ]

    def add(self, definition: AttributeDefinition) -> None:
        self._store.definitions[definition.id] = definition

    def delete(self, definition_id: UUID) -> None:
        self._store.definitions.pop(definition_id, None)


class InMemoryObjectAttributes:
    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def get(self, object_id: UUID, definition_id: UUID) -> ObjectAttribute | None:
        return self._store.object_attributes.get((object_id, definition_id))

    def set(self, attribute: ObjectAttribute) -> None:
        self._store.object_attributes[
            (attribute.object_id, attribute.definition_id)
        ] = attribute

    def remove(self, object_id: UUID, definition_id: UUID) -> None:
        self._store.object_attributes.pop((object_id, definition_id), None)

    def list_for_definition(self, definition_id: UUID) -> Sequence[ObjectAttribute]:
        return [
            attribute
            for (
                _,
                stored_definition,
            ), attribute in self._store.object_attributes.items()
            if stored_definition == definition_id
        ]

    def list_for_object(self, object_id: UUID) -> Sequence[ObjectAttribute]:
        return [
            attribute
            for (
                stored_object,
                _,
            ), attribute in self._store.object_attributes.items()
            if stored_object == object_id
        ]

    def delete_for_object(self, object_id: UUID) -> None:
        for key in [
            key for key in self._store.object_attributes if key[0] == object_id
        ]:
            del self._store.object_attributes[key]

    def delete_for_definition(self, definition_id: UUID) -> None:
        for key in [
            key for key in self._store.object_attributes if key[1] == definition_id
        ]:
            del self._store.object_attributes[key]


class NullTransactionManager:
    """Run operations directly without real transaction boundaries."""

    def begin(self) -> nullcontext[None]:
        return nullcontext()


class StubFileSystem:
    """Filesystem adapter backed by an explicit set of paths."""

    def __init__(self, files: set[Path] | None = None) -> None:
        self.files = files or set()

    def file_exists(self, path: Path) -> bool:
        return path in self.files

    def is_regular_file(self, path: Path) -> bool:
        return path in self.files


def seed_untagged(store: InMemoryStore) -> tuple[Tag, Branch]:
    """Create the built-in Untagged tag and its root branch."""
    tag = Tag.untagged()
    root = Branch(tag_id=tag.id)
    store.tags[tag.id] = tag
    store.branches[root.id] = root
    return tag, root


class RepositorySet:
    """Bundle of in-memory repositories sharing one store."""

    def __init__(self) -> None:
        self.store = InMemoryStore()
        self.objects = InMemoryObjects(self.store)
        self.tags = InMemoryTags(self.store)
        self.branches = InMemoryBranches(self.store)
        self.taggings = InMemoryTaggings(self.store)
        self.namespaces = InMemoryNamespaces(self.store)
        self.object_namespaces = InMemoryObjectNamespaces(self.store)
        self.definitions = InMemoryDefinitions(self.store)
        self.object_attributes = InMemoryObjectAttributes(self.store)
        self.transactions = NullTransactionManager()

    def seed_untagged(self) -> tuple[Tag, Branch]:
        return seed_untagged(self.store)
