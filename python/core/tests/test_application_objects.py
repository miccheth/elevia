"""Tests for the object application services."""

from __future__ import annotations

import unittest
from pathlib import Path

from fakes import RepositorySet, StubFileSystem

from elevia_core.application.objects import ObjectService, OSFileObjectService
from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    AttributeType,
    ObjectAttribute,
    ObjectNamespace,
)
from elevia_core.domain.objects import Object, OSFileObject
from elevia_core.domain.tags import Branch, Tag, Tagging
from elevia_core.errors import (
    ConfirmationRequiredError,
    FileNotAccessibleError,
    NotFoundError,
    ValidationError,
)


class ObjectServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.service = ObjectService(
            objects=self.repos.objects,
            taggings=self.repos.taggings,
            object_namespaces=self.repos.object_namespaces,
            object_attributes=self.repos.object_attributes,
            transactions=self.repos.transactions,
        )

    def test_rename_preserves_identity(self) -> None:
        obj = Object("Before")
        self.repos.objects.add(obj)

        renamed = self.service.rename(obj.id, "After")

        self.assertEqual(renamed.name, "After")
        self.assertEqual(renamed.id, obj.id)

    def test_get_missing_object_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.get(Object("Missing").id)

    def test_update_path_requires_confirmation(self) -> None:
        obj = OSFileObject("Photo", "a.jpg")
        self.repos.objects.add(obj)

        with self.assertRaises(ConfirmationRequiredError):
            self.service.update_file_path(obj.id, "b.jpg")
        self.assertEqual(obj.path, Path("a.jpg"))

        self.service.update_file_path(obj.id, "b.jpg", confirmed=True)
        self.assertEqual(obj.path, Path("b.jpg"))

    def test_update_path_rejects_plain_objects(self) -> None:
        obj = Object("Plain")
        self.repos.objects.add(obj)

        with self.assertRaises(ValidationError):
            self.service.update_file_path(obj.id, "b.jpg", confirmed=True)

    def test_remove_deletes_associations_not_the_file(self) -> None:
        obj = OSFileObject("Photo", "photo.jpg")
        self.repos.objects.add(obj)
        _tag, root = self.repos.seed_untagged()
        self.repos.taggings.add(Tagging(obj.id, root.id))
        namespace = AttributeNamespace("photo")
        self.repos.namespaces.add(namespace)
        self.repos.object_namespaces.add(ObjectNamespace(obj.id, namespace.id))
        definition = AttributeDefinition(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        self.repos.definitions.add(definition)
        self.repos.object_attributes.set(
            ObjectAttribute.create(obj.id, definition, 2026)
        )

        self.service.remove(obj.id)

        self.assertIsNone(self.repos.objects.get(obj.id))
        self.assertFalse(self.repos.taggings.list_for_object(obj.id))
        self.assertFalse(self.repos.object_namespaces.exists(obj.id, namespace.id))
        self.assertIsNone(self.repos.object_attributes.get(obj.id, definition.id))
        self.assertEqual(obj.path, Path("photo.jpg"))


class OSFileObjectServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.tag, self.root = self.repos.seed_untagged()
        self.files = StubFileSystem({Path("photo.jpg")})
        self.service = OSFileObjectService(
            objects=self.repos.objects,
            tags=self.repos.tags,
            branches=self.repos.branches,
            taggings=self.repos.taggings,
            filesystem=self.files,
            transactions=self.repos.transactions,
        )

    def test_import_without_branch_uses_untagged(self) -> None:
        obj = self.service.import_file("Photo", "photo.jpg")

        self.assertIsInstance(obj, OSFileObject)
        self.assertIsNotNone(self.repos.objects.get(obj.id))
        self.assertIsNotNone(self.repos.taggings.get(obj.id, self.root.id))

    def test_import_with_branch_uses_it(self) -> None:
        tag = Tag("Work")
        branch = Branch(tag_id=tag.id)
        self.repos.tags.add(tag)
        self.repos.branches.add(branch)

        obj = self.service.import_file("Photo", "photo.jpg", branch.id)

        self.assertIsNotNone(self.repos.taggings.get(obj.id, branch.id))
        self.assertIsNone(self.repos.taggings.get(obj.id, self.root.id))

    def test_import_missing_file_raises(self) -> None:
        with self.assertRaises(FileNotAccessibleError):
            self.service.import_file("Photo", "missing.jpg")
        self.assertFalse(self.repos.store.objects)

    def test_import_unknown_branch_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.service.import_file("Photo", "photo.jpg", Object("x").id)
        self.assertFalse(self.repos.store.objects)

    def test_check_availability_updates_the_object(self) -> None:
        obj = self.service.import_file("Photo", "photo.jpg")
        self.assertTrue(obj.is_available)

        self.files.files.clear()
        self.assertFalse(self.service.check_availability(obj.id))
        self.assertFalse(obj.is_available)

        self.files.files.add(Path("photo.jpg"))
        self.assertTrue(self.service.check_availability(obj.id))
        self.assertTrue(obj.is_available)


if __name__ == "__main__":
    unittest.main()
