"""Application services for tags and branches."""

from __future__ import annotations

from uuid import UUID

from elevia_core.application.ports.repositories import (
    BranchRepository,
    TaggingRepository,
    TagRepository,
)
from elevia_core.application.ports.transactions import TransactionManager
from elevia_core.domain.tags import Branch, Tag
from elevia_core.errors import ConflictError, NotFoundError, ValidationError


def _ensure_tag_graph_acyclic(
    branches: list[Branch],
    *,
    ignored_branch_id: UUID | None = None,
    extra_edge: tuple[UUID, UUID] | None = None,
) -> None:
    """Reject a tag graph that would contain a cycle (R62, R63).

    Args:
        branches: All existing branches.
        ignored_branch_id: Branch whose current parent link is replaced.
        extra_edge: Prospective ``(parent_tag_id, child_tag_id)`` edge.
    """
    by_id = {branch.id: branch for branch in branches}
    adjacency: dict[UUID, set[UUID]] = {}

    for branch in branches:
        if branch.id == ignored_branch_id or branch.parent_id is None:
            continue
        parent = by_id.get(branch.parent_id)
        if parent is not None:
            adjacency.setdefault(parent.tag_id, set()).add(branch.tag_id)

    if extra_edge is not None:
        adjacency.setdefault(extra_edge[0], set()).add(extra_edge[1])

    visiting: set[UUID] = set()
    visited: set[UUID] = set()

    def visit(tag_id: UUID) -> None:
        if tag_id in visited:
            return
        if tag_id in visiting:
            raise ConflictError("The change would create a cycle between tags.")
        visiting.add(tag_id)
        for child_id in adjacency.get(tag_id, ()):
            visit(child_id)
        visiting.remove(tag_id)
        visited.add(tag_id)

    for tag_id in list(adjacency):
        visit(tag_id)


class TagService:
    """Manage the tag registry (R8–R15)."""

    def __init__(
        self,
        tags: TagRepository,
        branches: BranchRepository,
        taggings: TaggingRepository,
        transactions: TransactionManager,
    ) -> None:
        self._tags = tags
        self._branches = branches
        self._taggings = taggings
        self._transactions = transactions

    def create(self, name: str) -> Tag:
        """Create a tag together with its root branch (R9, R18)."""
        tag = Tag(name=name)
        if self._tags.get_by_name(tag.name) is not None:
            raise ConflictError(f"A tag named {tag.name!r} already exists.")

        with self._transactions.begin():
            self._tags.add(tag)
            self._branches.add(Branch(tag_id=tag.id))

        return tag

    def rename(self, tag_id: UUID, name: str) -> Tag:
        """Rename a tag without changing its identity (R10, R14)."""
        tag = self._require_tag(tag_id)
        existing = self._tags.get_by_name(name)
        if existing is not None and existing.id != tag.id:
            raise ConflictError(f"A tag named {name!r} already exists.")

        tag.rename(name)

        with self._transactions.begin():
            self._tags.save(tag)

        return tag

    def delete(self, tag_id: UUID) -> None:
        """Delete a tag after its non-root branches are resolved (R11, R14).

        The tag must have no non-root branches and no tagging on its root
        branch, so no object loses its last assignment.

        Raises:
            ValidationError: If the tag is a system tag.
            ConflictError: If the tag still has branches or assignments.
        """
        tag = self._require_tag(tag_id)
        if tag.is_system:
            raise ValidationError("System tags cannot be deleted.")

        branches = list(self._branches.list_for_tag(tag_id))
        if any(not branch.is_root for branch in branches):
            raise ConflictError(
                "The tag still has non-root branches. Resolve them first."
            )

        roots = [branch for branch in branches if branch.is_root]
        if len(roots) != 1:
            raise ConflictError("The tag must have exactly one root branch.")
        root = roots[0]
        if self._taggings.list_for_branch(root.id):
            raise ConflictError(
                "The root branch still has assignments and cannot be deleted."
            )

        with self._transactions.begin():
            self._branches.delete(root.id)
            self._tags.delete(tag_id)

    def _require_tag(self, tag_id: UUID) -> Tag:
        tag = self._tags.get(tag_id)
        if tag is None:
            raise NotFoundError(f"Tag {tag_id} does not exist.")
        return tag


class BranchService:
    """Manage contextual branches (R16–R24, R61–R64)."""

    def __init__(
        self,
        tags: TagRepository,
        branches: BranchRepository,
        taggings: TaggingRepository,
        transactions: TransactionManager,
    ) -> None:
        self._tags = tags
        self._branches = branches
        self._taggings = taggings
        self._transactions = transactions

    def create(self, tag_id: UUID, parent_id: UUID) -> Branch:
        """Create an empty branch under an existing parent (R24).

        Root branches are created only together with their tag (R18), so a
        parent is required.

        Raises:
            NotFoundError: If the tag or parent does not exist.
            ConflictError: If the tag is a system tag, already appears under
                the parent, or would create a cycle.
        """
        tag = self._tags.get(tag_id)
        if tag is None:
            raise NotFoundError(f"Tag {tag_id} does not exist.")
        parent = self._require_branch(parent_id)

        if tag.is_system:
            raise ConflictError("A system tag can only have its root branch.")
        if self._branches.find_child(parent_id, tag_id) is not None:
            raise ConflictError("The tag already exists under this parent.")

        _ensure_tag_graph_acyclic(
            list(self._branches.list_all()),
            extra_edge=(parent.tag_id, tag_id),
        )

        branch = Branch(tag_id=tag_id, parent_id=parent_id)

        with self._transactions.begin():
            self._branches.add(branch)

        return branch

    def move(self, branch_id: UUID, new_parent_id: UUID) -> Branch:
        """Move a branch while preserving identity, descendants, and tagging (R22).

        Raises:
            NotFoundError: If the branch or destination does not exist.
            ConflictError: If the branch is a root, would move into itself or a
                descendant, already has the same tag under the destination, or
                would create a cycle between tags.
        """
        branch = self._require_branch(branch_id)
        new_parent = self._require_branch(new_parent_id)

        if branch.is_root:
            raise ConflictError("A root branch cannot be moved.")
        if branch.parent_id == new_parent.id:
            return branch

        self._require_not_descendant(branch, new_parent)
        conflict = self._branches.find_child(new_parent.id, branch.tag_id)
        if conflict is not None:
            raise ConflictError("The tag already exists under the destination parent.")

        _ensure_tag_graph_acyclic(
            list(self._branches.list_all()),
            ignored_branch_id=branch.id,
            extra_edge=(new_parent.tag_id, branch.tag_id),
        )

        branch.move_to(new_parent.id)

        with self._transactions.begin():
            self._branches.save(branch)

        return branch

    def delete(self, branch_id: UUID) -> None:
        """Delete a branch without children or assignments (R23).

        Raises:
            NotFoundError: If the branch does not exist.
            ConflictError: If the branch is a root or still has children or
                assignments.
        """
        branch = self._require_branch(branch_id)
        if branch.is_root:
            raise ConflictError("A root branch cannot be deleted on its own.")
        if self._branches.children_of(branch_id):
            raise ConflictError("The branch still has children.")
        if self._taggings.list_for_branch(branch_id):
            raise ConflictError("The branch still has assignments.")

        with self._transactions.begin():
            self._branches.delete(branch_id)

    def _require_branch(self, branch_id: UUID) -> Branch:
        branch = self._branches.get(branch_id)
        if branch is None:
            raise NotFoundError(f"Branch {branch_id} does not exist.")
        return branch

    def _require_not_descendant(self, branch: Branch, new_parent: Branch) -> None:
        """Reject moving a branch into itself or one of its descendants (R22)."""
        current: Branch | None = new_parent
        seen: set[UUID] = set()

        while current is not None:
            if current.id == branch.id:
                raise ConflictError(
                    "A branch cannot be moved into itself or a descendant."
                )
            if current.id in seen:
                raise ConflictError("The branch tree already contains a cycle.")
            seen.add(current.id)
            if current.parent_id is None:
                return
            current = self._branches.get(current.parent_id)


__all__ = ["BranchService", "TagService"]
