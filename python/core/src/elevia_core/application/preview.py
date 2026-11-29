"""Read-only previews of structural changes (R67–R70)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from elevia_core.application.ports.repositories import (
    AttributeDefinitionRepository,
    BranchRepository,
    NamespaceRepository,
    ObjectAttributeRepository,
    ObjectNamespaceRepository,
    ObjectRepository,
    TaggingRepository,
    TagRepository,
)
from elevia_core.application.tags import _ensure_tag_graph_acyclic
from elevia_core.domain.tags import Branch
from elevia_core.errors import ConflictError


@dataclass(frozen=True, slots=True)
class ChangePreview:
    """Impact and conflicts of a proposed structural change."""

    operation: str
    affected_objects: tuple[UUID, ...] = ()
    affected_branches: tuple[UUID, ...] = ()
    affected_definitions: tuple[UUID, ...] = ()
    conflicts: tuple[str, ...] = ()

    @property
    def has_conflicts(self) -> bool:
        """Whether the change would violate a business rule."""
        return bool(self.conflicts)


class PreviewService:
    """Describe the impact of supported changes without modifying data (R68)."""

    def __init__(
        self,
        objects: ObjectRepository,
        tags: TagRepository,
        branches: BranchRepository,
        taggings: TaggingRepository,
        namespaces: NamespaceRepository,
        definitions: AttributeDefinitionRepository,
        object_namespaces: ObjectNamespaceRepository,
        object_attributes: ObjectAttributeRepository,
    ) -> None:
        self._objects = objects
        self._tags = tags
        self._branches = branches
        self._taggings = taggings
        self._namespaces = namespaces
        self._definitions = definitions
        self._object_namespaces = object_namespaces
        self._object_attributes = object_attributes

    def preview_branch_move(
        self,
        branch_id: UUID,
        new_parent_id: UUID,
    ) -> ChangePreview:
        """Preview moving a branch under another parent."""
        branch = self._branches.get(branch_id)
        if branch is None:
            return ChangePreview(
                operation="branch.move",
                conflicts=(f"Branch {branch_id} does not exist.",),
            )

        new_parent = self._branches.get(new_parent_id)
        if new_parent is None:
            return ChangePreview(
                operation="branch.move",
                conflicts=(f"Branch {new_parent_id} does not exist.",),
            )

        subtree = self._subtree(branch_id)
        affected_objects = self._objects_for_branches(subtree)
        conflicts: list[str] = []

        if branch.is_root:
            conflicts.append("A root branch cannot be moved.")
        if branch.parent_id != new_parent.id:
            if self._is_descendant(new_parent, branch.id):
                conflicts.append(
                    "A branch cannot be moved into itself or a descendant."
                )
            if self._branches.find_child(new_parent.id, branch.tag_id) is not None:
                conflicts.append("The tag already exists under the destination parent.")
            try:
                _ensure_tag_graph_acyclic(
                    list(self._branches.list_all()),
                    ignored_branch_id=branch.id,
                    extra_edge=(new_parent.tag_id, branch.tag_id),
                )
            except ConflictError as error:
                conflicts.append(str(error))

        return ChangePreview(
            operation="branch.move",
            affected_objects=affected_objects,
            affected_branches=subtree,
            conflicts=tuple(conflicts),
        )

    def preview_branch_delete(self, branch_id: UUID) -> ChangePreview:
        """Preview deleting an empty branch."""
        branch = self._branches.get(branch_id)
        if branch is None:
            return ChangePreview(
                operation="branch.delete",
                conflicts=(f"Branch {branch_id} does not exist.",),
            )

        conflicts: list[str] = []
        if branch.is_root:
            conflicts.append("A root branch cannot be deleted on its own.")
        if self._branches.children_of(branch_id):
            conflicts.append("The branch still has children.")
        if self._taggings.list_for_branch(branch_id):
            conflicts.append("The branch still has assignments.")

        return ChangePreview(
            operation="branch.delete",
            affected_branches=(branch_id,),
            conflicts=tuple(conflicts),
        )

    def preview_tag_delete(self, tag_id: UUID) -> ChangePreview:
        """Preview deleting a tag and its root branch."""
        tag = self._tags.get(tag_id)
        if tag is None:
            return ChangePreview(
                operation="tag.delete",
                conflicts=(f"Tag {tag_id} does not exist.",),
            )

        branches = list(self._branches.list_for_tag(tag_id))
        roots = [branch for branch in branches if branch.is_root]
        affected_objects: set[UUID] = set()
        conflicts: list[str] = []

        if tag.is_system:
            conflicts.append("System tags cannot be deleted.")
        if any(not branch.is_root for branch in branches):
            conflicts.append("The tag still has non-root branches. Resolve them first.")
        if len(roots) != 1:
            conflicts.append("The tag must have exactly one root branch.")
        for root in roots:
            affected_objects.update(
                tagging.object_id for tagging in self._taggings.list_for_branch(root.id)
            )
        if affected_objects:
            conflicts.append(
                "The root branch still has assignments and cannot be deleted."
            )

        return ChangePreview(
            operation="tag.delete",
            affected_objects=tuple(sorted(affected_objects, key=str)),
            affected_branches=tuple(branch.id for branch in branches),
            conflicts=tuple(conflicts),
        )

    def preview_namespace_delete(self, namespace_id: UUID) -> ChangePreview:
        """Preview deleting a namespace and everything it owns (R35)."""
        if self._namespaces.get(namespace_id) is None:
            return ChangePreview(
                operation="namespace.delete",
                conflicts=(f"Attribute namespace {namespace_id} does not exist.",),
            )

        definitions = list(self._definitions.list_for_namespace(namespace_id))
        affected_objects = {
            assignment.object_id
            for assignment in self._object_namespaces.list_for_namespace(namespace_id)
        }
        for definition in definitions:
            affected_objects.update(
                attribute.object_id
                for attribute in self._object_attributes.list_for_definition(
                    definition.id
                )
            )

        return ChangePreview(
            operation="namespace.delete",
            affected_objects=tuple(sorted(affected_objects, key=str)),
            affected_definitions=tuple(definition.id for definition in definitions),
        )

    def preview_definition_delete(self, definition_id: UUID) -> ChangePreview:
        """Preview deleting a definition and its values (R40)."""
        if self._definitions.get(definition_id) is None:
            return ChangePreview(
                operation="definition.delete",
                conflicts=(f"Attribute definition {definition_id} does not exist.",),
            )

        values = self._object_attributes.list_for_definition(definition_id)
        return ChangePreview(
            operation="definition.delete",
            affected_objects=tuple(
                sorted({attribute.object_id for attribute in values}, key=str)
            ),
            affected_definitions=(definition_id,),
        )

    def preview_object_remove(self, object_id: UUID) -> ChangePreview:
        """Preview removing an object and its Elevia data (R5, R48).

        The original file is never part of the change.
        """
        if self._objects.get(object_id) is None:
            return ChangePreview(
                operation="object.remove",
                conflicts=(f"Object {object_id} does not exist.",),
            )

        attributes = self._object_attributes.list_for_object(object_id)

        return ChangePreview(
            operation="object.remove",
            affected_objects=(object_id,),
            affected_definitions=tuple(
                sorted(
                    {attribute.definition_id for attribute in attributes},
                    key=str,
                )
            ),
        )

    def _subtree(self, branch_id: UUID) -> tuple[UUID, ...]:
        """Return a branch and all its descendants."""
        all_branches = list(self._branches.list_all())
        children: dict[UUID, list[Branch]] = {}
        for candidate in all_branches:
            if candidate.parent_id is not None:
                children.setdefault(candidate.parent_id, []).append(candidate)

        result: list[UUID] = []
        pending = [branch_id]
        seen: set[UUID] = set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            result.append(current)
            pending.extend(child.id for child in children.get(current, ()))

        return tuple(result)

    def _objects_for_branches(
        self,
        branch_ids: tuple[UUID, ...],
    ) -> tuple[UUID, ...]:
        objects: set[UUID] = set()
        for branch_id in branch_ids:
            objects.update(
                tagging.object_id
                for tagging in self._taggings.list_for_branch(branch_id)
            )
        return tuple(sorted(objects, key=str))

    def _is_descendant(self, candidate: Branch, ancestor_id: UUID) -> bool:
        current: Branch | None = candidate
        seen: set[UUID] = set()
        while current is not None:
            if current.id in seen:
                return True
            seen.add(current.id)
            if current.id == ancestor_id:
                return True
            if current.parent_id is None:
                return False
            current = self._branches.get(current.parent_id)
        return False


__all__ = ["ChangePreview", "PreviewService"]
