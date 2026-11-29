"""Tests for the tag, branch, and tagging domain model."""

from __future__ import annotations

import unittest
from uuid import uuid4

from elevia_core.domain.tags import UNTAGGED_TAG_NAME, Branch, Tag, Tagging
from elevia_core.errors import NameNotAllowedError, ValidationError


class TagTests(unittest.TestCase):
    def test_rejects_invalid_names(self) -> None:
        invalid_names = (
            "",
            " Work",
            "Work ",
            "a.b",
            'a"b',
            "a\\b",
            "a*b",
            "a\tb",
            "a\nb",
        )
        for name in invalid_names:
            with self.subTest(name=name), self.assertRaises(NameNotAllowedError):
                Tag(name=name)

    def test_accepts_valid_names(self) -> None:
        for name in ("Work", "Ferrari 250", "Café", "Contracts"):
            with self.subTest(name=name):
                self.assertEqual(Tag(name=name).name, name)

    def test_untagged_is_a_system_tag(self) -> None:
        tag = Tag.untagged()
        self.assertEqual(tag.name, UNTAGGED_TAG_NAME)
        self.assertTrue(tag.is_system)

    def test_system_tag_cannot_be_renamed(self) -> None:
        with self.assertRaises(ValidationError):
            Tag.untagged().rename("Other")

    def test_rename_preserves_identity(self) -> None:
        tag = Tag(name="Work")
        original_id = tag.id
        tag.rename("Projects")
        self.assertEqual(tag.name, "Projects")
        self.assertEqual(tag.id, original_id)


class BranchTests(unittest.TestCase):
    def test_root_branch_has_no_parent(self) -> None:
        branch = Branch(tag_id=uuid4())
        self.assertTrue(branch.is_root)
        self.assertIsNone(branch.parent_id)

    def test_child_branch_is_not_root(self) -> None:
        branch = Branch(tag_id=uuid4(), parent_id=uuid4())
        self.assertFalse(branch.is_root)

    def test_move_preserves_identity(self) -> None:
        branch = Branch(tag_id=uuid4())
        original_id = branch.id
        parent_id = uuid4()
        branch.move_to(parent_id)
        self.assertEqual(branch.parent_id, parent_id)
        self.assertEqual(branch.id, original_id)


class TaggingTests(unittest.TestCase):
    def test_tagging_is_an_immutable_object_branch_pair(self) -> None:
        object_id = uuid4()
        branch_id = uuid4()
        tagging = Tagging(object_id=object_id, branch_id=branch_id)
        self.assertEqual(tagging, Tagging(object_id=object_id, branch_id=branch_id))
        self.assertEqual(
            hash(tagging), hash(Tagging(object_id=object_id, branch_id=branch_id))
        )

    def test_tagging_does_not_carry_a_separate_identity(self) -> None:
        self.assertEqual(
            set(Tagging.__dataclass_fields__),
            {"object_id", "branch_id"},
        )


if __name__ == "__main__":
    unittest.main()
