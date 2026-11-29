"""Tests for the tag and branch application services."""

from __future__ import annotations

import unittest

from fakes import RepositorySet

from elevia_core.application.tagging import TaggingService
from elevia_core.application.tags import BranchService, TagService
from elevia_core.domain.objects import Object
from elevia_core.domain.tags import Branch, Tagging
from elevia_core.errors import ConflictError, NotFoundError, ValidationError


class TagServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.service = TagService(
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            transactions=self.repos.transactions,
        )

    def test_create_tag_adds_its_root_branch(self) -> None:
        tag = self.service.create("Work")

        root = self.repos.branches.find_root(tag.id)
        self.assertIsNotNone(root)
        self.assertTrue(root.is_root)

    def test_duplicate_name_is_case_insensitive(self) -> None:
        self.service.create("Work")

        with self.assertRaises(ConflictError):
            self.service.create("WORK")

    def test_rename_preserves_identity(self) -> None:
        tag = self.service.create("Work")

        renamed = self.service.rename(tag.id, "Projects")

        self.assertEqual(renamed.id, tag.id)
        self.assertEqual(renamed.name, "Projects")

    def test_rename_rejects_duplicate_name(self) -> None:
        self.service.create("Work")
        other = self.service.create("Projects")

        with self.assertRaises(ConflictError):
            self.service.rename(other.id, "work")

    def test_system_tag_cannot_be_renamed_or_deleted(self) -> None:
        tag, _ = self.repos.seed_untagged()

        with self.assertRaises(ValidationError):
            self.service.rename(tag.id, "Other")
        with self.assertRaises(ValidationError):
            self.service.delete(tag.id)

    def test_delete_empty_tag_removes_its_root_branch(self) -> None:
        tag = self.service.create("Work")
        root = self.repos.branches.find_root(tag.id)

        self.service.delete(tag.id)

        self.assertIsNone(self.repos.tags.get(tag.id))
        self.assertIsNone(self.repos.branches.get(root.id))

    def test_delete_tag_with_non_root_branch_conflicts(self) -> None:
        work = self.service.create("Work")
        relationships = self.service.create("Relationships")
        relationship_root = self.repos.branches.find_root(relationships.id)
        self.repos.branches.add(Branch(tag_id=work.id, parent_id=relationship_root.id))

        with self.assertRaises(ConflictError):
            self.service.delete(work.id)

    def test_delete_tag_with_root_assignment_conflicts(self) -> None:
        work = self.service.create("Work")
        root = self.repos.branches.find_root(work.id)
        obj = Object("Document")
        self.repos.objects.add(obj)
        self.repos.taggings.add(Tagging(obj.id, root.id))

        with self.assertRaises(ConflictError):
            self.service.delete(work.id)

    def test_delete_missing_tag_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.delete(Object("x").id)


class BranchServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.tag_service = TagService(
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            transactions=self.repos.transactions,
        )
        self.service = BranchService(
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            transactions=self.repos.transactions,
        )
        self.tagging_service = TaggingService(
            objects=self.repos.objects,
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            transactions=self.repos.transactions,
        )

    def _root(self, tag_id):
        return self.repos.branches.find_root(tag_id)

    def test_create_branch_under_parent(self) -> None:
        work = self.tag_service.create("Work")
        ferrari = self.tag_service.create("Ferrari")
        parent = self._root(work.id)

        branch = self.service.create(ferrari.id, parent.id)

        self.assertEqual(branch.parent_id, parent.id)
        self.assertEqual(branch.tag_id, ferrari.id)

    def test_create_duplicate_under_same_parent_conflicts(self) -> None:
        work = self.tag_service.create("Work")
        ferrari = self.tag_service.create("Ferrari")
        parent = self._root(work.id)
        self.service.create(ferrari.id, parent.id)

        with self.assertRaises(ConflictError):
            self.service.create(ferrari.id, parent.id)

    def test_system_tag_cannot_have_extra_branches(self) -> None:
        parent_tag = self.tag_service.create("Work")
        untagged, _ = self.repos.seed_untagged()

        with self.assertRaises(ConflictError):
            self.service.create(untagged.id, self._root(parent_tag.id).id)

    def test_creating_reverse_tag_edge_conflicts(self) -> None:
        work = self.tag_service.create("Work")
        interests = self.tag_service.create("Interests")
        interests_branch = self.service.create(interests.id, self._root(work.id).id)

        with self.assertRaises(ConflictError):
            self.service.create(work.id, interests_branch.id)

    def test_move_branch_changes_parent(self) -> None:
        work = self.tag_service.create("Work")
        interests = self.tag_service.create("Interests")
        ferrari = self.tag_service.create("Ferrari")
        ferrari_branch = self.service.create(ferrari.id, self._root(work.id).id)
        interests_branch = self.service.create(interests.id, self._root(work.id).id)

        moved = self.service.move(ferrari_branch.id, interests_branch.id)

        self.assertEqual(moved.parent_id, interests_branch.id)
        self.assertEqual(moved.id, ferrari_branch.id)

    def test_move_into_descendant_conflicts(self) -> None:
        root_tag = self.tag_service.create("Root")
        middle = self.tag_service.create("Middle")
        leaf = self.tag_service.create("Leaf")
        root = self._root(root_tag.id)
        middle_branch = self.service.create(middle.id, root.id)
        leaf_branch = self.service.create(leaf.id, middle_branch.id)

        with self.assertRaises(ConflictError):
            self.service.move(middle_branch.id, leaf_branch.id)

    def test_root_branch_cannot_move(self) -> None:
        work = self.tag_service.create("Work")
        interests = self.tag_service.create("Interests")

        with self.assertRaises(ConflictError):
            self.service.move(self._root(work.id).id, self._root(interests.id).id)

    def test_move_conflicts_with_existing_tag_under_destination(self) -> None:
        work = self.tag_service.create("Work")
        interests = self.tag_service.create("Interests")
        ferrari = self.tag_service.create("Ferrari")
        ferrari_branch = self.service.create(ferrari.id, self._root(work.id).id)
        interests_branch = self.service.create(interests.id, self._root(work.id).id)
        self.service.create(ferrari.id, interests_branch.id)

        with self.assertRaises(ConflictError):
            self.service.move(ferrari_branch.id, interests_branch.id)

    def test_delete_branch_with_child_conflicts(self) -> None:
        root_tag = self.tag_service.create("Root")
        child = self.tag_service.create("Child")
        grandchild = self.tag_service.create("Grandchild")
        branch = self.service.create(child.id, self._root(root_tag.id).id)
        self.service.create(grandchild.id, branch.id)

        with self.assertRaises(ConflictError):
            self.service.delete(branch.id)

    def test_delete_branch_with_assignment_conflicts(self) -> None:
        root_tag = self.tag_service.create("Root")
        child = self.tag_service.create("Child")
        branch = self.service.create(child.id, self._root(root_tag.id).id)
        self.repos.seed_untagged()
        obj = Object("Document")
        self.repos.objects.add(obj)
        self.tagging_service.assign(obj.id, branch.id)

        with self.assertRaises(ConflictError):
            self.service.delete(branch.id)

    def test_delete_empty_branch(self) -> None:
        root_tag = self.tag_service.create("Root")
        child = self.tag_service.create("Child")
        branch = self.service.create(child.id, self._root(root_tag.id).id)

        self.service.delete(branch.id)

        self.assertIsNone(self.repos.branches.get(branch.id))

    def test_create_unknown_parent_raises(self) -> None:
        child = self.tag_service.create("Child")

        with self.assertRaises(NotFoundError):
            self.service.create(child.id, Object("x").id)


if __name__ == "__main__":
    unittest.main()
