"""Application service for object-to-branch assignments."""

from __future__ import annotations

from uuid import UUID

from elevia_core.application.ports.repositories import (
    BranchRepository,
    ObjectRepository,
    TaggingRepository,
    TagRepository,
)
from elevia_core.application.ports.transactions import TransactionManager
from elevia_core.domain.tags import UNTAGGED_TAG_NAME, Branch, Tag, Tagging
from elevia_core.errors import NotFoundError, ValidationError


def find_untagged_root(
    tags: TagRepository,
    branches: BranchRepository,
) -> tuple[Tag, Branch]:
    """Return the built-in ``Untagged`` tag and its root branch.

    Raises:
        NotFoundError: If the seed has not created the tag or its root branch.
    """
    tag = tags.get_by_name(UNTAGGED_TAG_NAME)
    if tag is None:
        raise NotFoundError("The built-in Untagged tag does not exist.")

    root = branches.find_root(tag.id)
    if root is None:
        raise NotFoundError("The root branch of the Untagged tag does not exist.")

    return tag, root


class TaggingService:
    """Assign, transfer, and remove object-to-branch tagging (R25–R32)."""

    def __init__(
        self,
        objects: ObjectRepository,
        tags: TagRepository,
        branches: BranchRepository,
        taggings: TaggingRepository,
        transactions: TransactionManager,
    ) -> None:
        self._objects = objects
        self._tags = tags
        self._branches = branches
        self._taggings = taggings
        self._transactions = transactions

    def assign(
        self,
        object_id: UUID,
        branch_id: UUID | None = None,
    ) -> Tagging | None:
        """Assign an object to a branch.

        When ``branch_id`` is ``None``, the object must end up without ordinary
        assignments: an untagged object keeps or receives its ``Untagged``
        assignment, while an object with ordinary assignments is left
        unchanged (R1, R31). Assigning an ordinary branch to an object assigned
        only to ``Untagged`` removes the ``Untagged`` assignment (R28).

        Args:
            object_id: Identifier of the object to assign.
            branch_id: Destination branch, or ``None`` for ``Untagged``.

        Returns:
            The existing or newly created tagging, or ``None`` when the request
            has no effect.

        Raises:
            NotFoundError: If the object or branch does not exist.
        """
        self._require_object(object_id)
        untagged_tag, untagged_root = find_untagged_root(self._tags, self._branches)

        if branch_id is None:
            branch = untagged_root
        else:
            branch = self._require_branch(branch_id)

        assignments = list(self._taggings.list_for_object(object_id))
        only_untagged = bool(assignments) and all(
            self._is_untagged(assignment.branch_id, untagged_tag.id)
            for assignment in assignments
        )

        if branch.id == untagged_root.id:
            existing = self._taggings.get(object_id, branch.id)
            if existing is not None:
                return existing
            if assignments:
                # The object already has ordinary assignments, so ``Untagged``
                # must not be added. Remove a stray assignment if present.
                stray = [
                    assignment
                    for assignment in assignments
                    if self._is_untagged(assignment.branch_id, untagged_tag.id)
                ]
                if stray:
                    with self._transactions.begin():
                        for assignment in stray:
                            self._taggings.remove(
                                assignment.object_id, assignment.branch_id
                            )
                return None

            tagging = Tagging(object_id=object_id, branch_id=branch.id)
            with self._transactions.begin():
                self._taggings.add(tagging)
            return tagging

        existing = self._taggings.get(object_id, branch.id)
        if existing is not None:
            return existing

        tagging = Tagging(object_id=object_id, branch_id=branch.id)
        with self._transactions.begin():
            self._taggings.add(tagging)
            if only_untagged:
                for assignment in assignments:
                    self._taggings.remove(assignment.object_id, assignment.branch_id)
        return tagging

    def transfer(
        self,
        object_id: UUID,
        from_branch_id: UUID,
        to_branch_id: UUID,
    ) -> Tagging:
        """Move an assignment from one branch to another (R29, R31).

        The source assignment must exist. If the destination assignment
        already exists, the source assignment is removed and no duplicate is
        created. Moving to the ``Untagged`` branch is rejected because it would
        leave the object with ``Untagged`` and ordinary assignments at the same
        time; use :meth:`remove` instead.

        Raises:
            NotFoundError: If the object, a branch, or the source assignment
                does not exist.
            ValidationError: If the destination is the ``Untagged`` root.
        """
        self._require_object(object_id)
        self._require_branch(from_branch_id)
        to_branch = self._require_branch(to_branch_id)
        _, untagged_root = find_untagged_root(self._tags, self._branches)

        if to_branch.id == untagged_root.id:
            raise ValidationError(
                "Transfer to Untagged is not allowed. Remove the assignment instead."
            )

        if from_branch_id == to_branch_id:
            source = self._taggings.get(object_id, from_branch_id)
            if source is None:
                raise NotFoundError("The source assignment does not exist.")
            return source

        with self._transactions.begin():
            source = self._taggings.get(object_id, from_branch_id)
            if source is None:
                raise NotFoundError("The source assignment does not exist.")

            destination = self._taggings.get(object_id, to_branch_id)
            if destination is None:
                destination = Tagging(
                    object_id=object_id,
                    branch_id=to_branch_id,
                )
                self._taggings.add(destination)

            self._taggings.remove(object_id, from_branch_id)
            return destination

    def remove(self, object_id: UUID, branch_id: UUID) -> bool:
        """Remove an object-to-branch assignment.

        When the last assignment is removed, the object is assigned to
        ``Untagged`` (R28). Removing the only ``Untagged`` assignment has no
        effect.

        Returns:
            ``True`` if an assignment was removed, ``False`` otherwise.

        Raises:
            NotFoundError: If the object or branch does not exist.
        """
        self._require_object(object_id)
        branch = self._require_branch(branch_id)
        untagged_tag, untagged_root = find_untagged_root(self._tags, self._branches)

        with self._transactions.begin():
            existing = self._taggings.get(object_id, branch_id)
            if existing is None:
                return False

            assignments = self._taggings.list_for_object(object_id)
            if (
                len(assignments) == 1
                and branch.tag_id == untagged_tag.id
                and branch.id == untagged_root.id
            ):
                return False

            self._taggings.remove(object_id, branch_id)

            if not self._taggings.list_for_object(object_id):
                self._taggings.add(
                    Tagging(object_id=object_id, branch_id=untagged_root.id)
                )

            return True

    def _require_object(self, object_id: UUID) -> None:
        if self._objects.get(object_id) is None:
            raise NotFoundError(f"Object {object_id} does not exist.")

    def _require_branch(self, branch_id: UUID) -> Branch:
        branch = self._branches.get(branch_id)
        if branch is None:
            raise NotFoundError(f"Branch {branch_id} does not exist.")
        return branch

    def _is_untagged(self, branch_id: UUID, untagged_tag_id: UUID) -> bool:
        branch = self._branches.get(branch_id)
        return branch is not None and branch.tag_id == untagged_tag_id
