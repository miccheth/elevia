"""Tests for the tagging application service."""

from __future__ import annotations

import unittest

from fakes import RepositorySet

from elevia_core.application.tagging import TaggingService
from elevia_core.domain.objects import Object
from elevia_core.domain.tags import Branch, Tag
from elevia_core.errors import NotFoundError, ValidationError


class TaggingServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.untagged, self.untagged_root = self.repos.seed_untagged()
        self.service = TaggingService(
            objects=self.repos.objects,
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            transactions=self.repos.transactions,
        )
        self.obj = Object("Document")
        self.repos.objects.add(self.obj)

        self.work = Tag("Work")
        self.work_root = Branch(tag_id=self.work.id)
        self.repos.tags.add(self.work)
        self.repos.branches.add(self.work_root)

        self.ferrari = Tag("Ferrari")
        self.ferrari_branch = Branch(
            tag_id=self.ferrari.id,
            parent_id=self.work_root.id,
        )
        self.repos.tags.add(self.ferrari)
        self.repos.branches.add(self.ferrari_branch)

    def test_assign_without_branch_uses_untagged(self) -> None:
        tagging = self.service.assign(self.obj.id)

        self.assertIsNotNone(tagging)
        self.assertEqual(tagging.branch_id, self.untagged_root.id)

    def test_assign_ordinary_branch_removes_only_untagged(self) -> None:
        self.service.assign(self.obj.id)

        self.service.assign(self.obj.id, self.work_root.id)

        self.assertIsNone(self.repos.taggings.get(self.obj.id, self.untagged_root.id))
        self.assertIsNotNone(self.repos.taggings.get(self.obj.id, self.work_root.id))

    def test_assign_untagged_has_no_effect_when_contexts_exist(self) -> None:
        self.service.assign(self.obj.id, self.work_root.id)

        result = self.service.assign(self.obj.id)

        self.assertIsNone(result)
        self.assertIsNone(self.repos.taggings.get(self.obj.id, self.untagged_root.id))
        self.assertIsNotNone(self.repos.taggings.get(self.obj.id, self.work_root.id))

    def test_assign_is_idempotent(self) -> None:
        first = self.service.assign(self.obj.id, self.work_root.id)
        second = self.service.assign(self.obj.id, self.work_root.id)

        self.assertEqual(first, second)
        self.assertEqual(
            len(self.repos.taggings.list_for_object(self.obj.id)),
            1,
        )

    def test_assign_unknown_object_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.assign(Object("Missing").id)

    def test_assign_unknown_branch_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.assign(self.obj.id, Object("x").id)

    def test_remove_last_ordinary_assignment_restores_untagged(self) -> None:
        self.service.assign(self.obj.id, self.work_root.id)

        removed = self.service.remove(self.obj.id, self.work_root.id)

        self.assertTrue(removed)
        self.assertIsNotNone(
            self.repos.taggings.get(self.obj.id, self.untagged_root.id)
        )

    def test_remove_only_untagged_assignment_has_no_effect(self) -> None:
        self.service.assign(self.obj.id)

        removed = self.service.remove(self.obj.id, self.untagged_root.id)

        self.assertFalse(removed)
        self.assertIsNotNone(
            self.repos.taggings.get(self.obj.id, self.untagged_root.id)
        )

    def test_remove_missing_assignment_has_no_effect(self) -> None:
        self.assertFalse(self.service.remove(self.obj.id, self.work_root.id))

    def test_transfer_moves_assignment(self) -> None:
        self.service.assign(self.obj.id, self.work_root.id)

        tagging = self.service.transfer(
            self.obj.id,
            self.work_root.id,
            self.ferrari_branch.id,
        )

        self.assertEqual(tagging.branch_id, self.ferrari_branch.id)
        self.assertIsNone(self.repos.taggings.get(self.obj.id, self.work_root.id))
        self.assertIsNotNone(
            self.repos.taggings.get(self.obj.id, self.ferrari_branch.id)
        )

    def test_transfer_to_untagged_is_rejected(self) -> None:
        self.service.assign(self.obj.id, self.work_root.id)

        with self.assertRaises(ValidationError):
            self.service.transfer(
                self.obj.id,
                self.work_root.id,
                self.untagged_root.id,
            )

    def test_transfer_requires_source_assignment(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.transfer(
                self.obj.id,
                self.work_root.id,
                self.ferrari_branch.id,
            )

    def test_transfer_to_same_branch_is_a_no_op(self) -> None:
        self.service.assign(self.obj.id, self.work_root.id)

        tagging = self.service.transfer(
            self.obj.id,
            self.work_root.id,
            self.work_root.id,
        )

        self.assertEqual(tagging.branch_id, self.work_root.id)


if __name__ == "__main__":
    unittest.main()
