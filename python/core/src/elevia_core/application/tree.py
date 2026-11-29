"""Read-only construction of the tag branch tree."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from elevia_core.application.ports.repositories import (
    BranchRepository,
    TagRepository,
)
from elevia_core.domain.tags import Branch, Tag
from elevia_core.errors import ConflictError, NotFoundError


@dataclass(frozen=True, slots=True)
class BranchNode:
    """A branch with its tag and ordered children."""

    branch: Branch
    tag: Tag
    children: tuple[BranchNode, ...] = ()


class TagBranchTreeService:
    """Build the branch tree without modifying it (R9, R16–R21)."""

    def __init__(self, tags: TagRepository, branches: BranchRepository) -> None:
        self._tags = tags
        self._branches = branches

    def build(self) -> tuple[BranchNode, ...]:
        """Return the root nodes of the branch tree.

        Children and roots are sorted by tag name, then branch identifier, so
        repeated calls return the same order.

        Raises:
            NotFoundError: If a branch references a tag that does not exist.
            ConflictError: If the stored branch tree contains a cycle.
        """
        branches = list(self._branches.list_all())
        tags = {branch.tag_id: self._require_tag(branch.tag_id) for branch in branches}

        children: dict[UUID, list[Branch]] = {}
        roots: list[Branch] = []
        for branch in branches:
            if branch.parent_id is None:
                roots.append(branch)
                continue
            children.setdefault(branch.parent_id, []).append(branch)

        def build_node(branch: Branch, path: frozenset[UUID]) -> BranchNode:
            if branch.id in path:
                raise ConflictError("The branch tree contains a cycle.")
            next_path = path | {branch.id}
            child_nodes = tuple(
                build_node(child, next_path)
                for child in sorted(
                    children.get(branch.id, ()),
                    key=lambda item: (tags[item.tag_id].name.casefold(), str(item.id)),
                )
            )
            return BranchNode(
                branch=branch,
                tag=tags[branch.tag_id],
                children=child_nodes,
            )

        return tuple(
            build_node(root, frozenset())
            for root in sorted(
                roots,
                key=lambda item: (tags[item.tag_id].name.casefold(), str(item.id)),
            )
        )

    def _require_tag(self, tag_id: UUID) -> Tag:
        tag = self._tags.get(tag_id)
        if tag is None:
            raise NotFoundError(f"Tag {tag_id} does not exist.")
        return tag


__all__ = ["BranchNode", "TagBranchTreeService"]
