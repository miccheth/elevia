"""Tests for the attribute application services."""

from __future__ import annotations

import unittest

from fakes import RepositorySet

from elevia_core.application.attributes import (
    AttributeDefinitionService,
    AttributeNamespaceService,
    ObjectAttributeService,
    ObjectNamespaceService,
)
from elevia_core.domain.attributes import AttributeType
from elevia_core.domain.objects import Object
from elevia_core.errors import (
    AttributeValueError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


class AttributeServiceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.repos = RepositorySet()
        self.namespaces = AttributeNamespaceService(
            namespaces=self.repos.namespaces,
            definitions=self.repos.definitions,
            object_namespaces=self.repos.object_namespaces,
            object_attributes=self.repos.object_attributes,
            transactions=self.repos.transactions,
        )
        self.definitions = AttributeDefinitionService(
            definitions=self.repos.definitions,
            namespaces=self.repos.namespaces,
            object_attributes=self.repos.object_attributes,
            transactions=self.repos.transactions,
        )
        self.object_namespaces = ObjectNamespaceService(
            objects=self.repos.objects,
            namespaces=self.repos.namespaces,
            object_namespaces=self.repos.object_namespaces,
            transactions=self.repos.transactions,
        )
        self.object_attributes = ObjectAttributeService(
            objects=self.repos.objects,
            definitions=self.repos.definitions,
            object_namespaces=self.repos.object_namespaces,
            object_attributes=self.repos.object_attributes,
            transactions=self.repos.transactions,
        )
        self.obj = Object("Document")
        self.repos.objects.add(self.obj)


class AttributeNamespaceServiceTests(AttributeServiceTestCase):
    def test_create_namespace(self) -> None:
        namespace = self.namespaces.create("photo")

        self.assertEqual(namespace.name, "photo")
        self.assertIsNotNone(self.repos.namespaces.get(namespace.id))

    def test_duplicate_name_is_case_insensitive(self) -> None:
        self.namespaces.create("photo")

        with self.assertRaises(ConflictError):
            self.namespaces.create("PHOTO")

    def test_rename_rejects_duplicate(self) -> None:
        self.namespaces.create("photo")
        other = self.namespaces.create("invoice")

        with self.assertRaises(ConflictError):
            self.namespaces.rename(other.id, "photo")

    def test_delete_removes_definitions_assignments_and_values(self) -> None:
        namespace = self.namespaces.create("photo")
        definition = self.definitions.create(
            "year",
            AttributeType.NUMBER,
            namespace_id=namespace.id,
        )
        self.object_namespaces.assign(self.obj.id, namespace.id)
        self.object_attributes.set(self.obj.id, definition.id, 2026)

        self.namespaces.delete(namespace.id)

        self.assertIsNone(self.repos.namespaces.get(namespace.id))
        self.assertIsNone(self.repos.definitions.get(definition.id))
        self.assertFalse(self.repos.object_namespaces.exists(self.obj.id, namespace.id))
        self.assertIsNone(self.repos.object_attributes.get(self.obj.id, definition.id))


class AttributeDefinitionServiceTests(AttributeServiceTestCase):
    def test_create_free_definition(self) -> None:
        definition = self.definitions.create("color", AttributeType.TEXT)

        self.assertIsNone(definition.namespace_id)
        self.assertIsNotNone(self.repos.definitions.get(definition.id))

    def test_create_definition_requires_existing_namespace(self) -> None:
        with self.assertRaises(NotFoundError):
            self.definitions.create(
                "year",
                AttributeType.NUMBER,
                namespace_id=Object("x").id,
            )

    def test_duplicate_key_in_namespace_conflicts_case_insensitively(self) -> None:
        namespace = self.namespaces.create("photo")
        self.definitions.create("year", AttributeType.NUMBER, namespace_id=namespace.id)

        with self.assertRaises(ConflictError):
            self.definitions.create(
                "YEAR", AttributeType.NUMBER, namespace_id=namespace.id
            )

    def test_same_key_is_allowed_in_different_namespaces(self) -> None:
        photo = self.namespaces.create("photo")
        invoice = self.namespaces.create("invoice")

        self.definitions.create("year", AttributeType.NUMBER, namespace_id=photo.id)
        self.definitions.create("year", AttributeType.NUMBER, namespace_id=invoice.id)

    def test_free_key_does_not_conflict_with_namespaced_key(self) -> None:
        namespace = self.namespaces.create("photo")
        self.definitions.create("year", AttributeType.NUMBER, namespace_id=namespace.id)

        self.definitions.create("year", AttributeType.NUMBER)

    def test_delete_definition_removes_values(self) -> None:
        definition = self.definitions.create("color", AttributeType.TEXT)
        self.object_attributes.set(self.obj.id, definition.id, "red")

        self.definitions.delete(definition.id)

        self.assertIsNone(self.repos.definitions.get(definition.id))
        self.assertIsNone(self.repos.object_attributes.get(self.obj.id, definition.id))


class ObjectNamespaceServiceTests(AttributeServiceTestCase):
    def test_assign_is_idempotent(self) -> None:
        namespace = self.namespaces.create("photo")

        first = self.object_namespaces.assign(self.obj.id, namespace.id)
        second = self.object_namespaces.assign(self.obj.id, namespace.id)

        self.assertEqual(first, second)
        self.assertTrue(self.repos.object_namespaces.exists(self.obj.id, namespace.id))

    def test_assign_missing_namespace_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.object_namespaces.assign(self.obj.id, Object("x").id)


class ObjectAttributeServiceTests(AttributeServiceTestCase):
    def test_namespaced_value_requires_namespace_assignment(self) -> None:
        namespace = self.namespaces.create("photo")
        definition = self.definitions.create(
            "year",
            AttributeType.NUMBER,
            namespace_id=namespace.id,
        )

        with self.assertRaises(ValidationError):
            self.object_attributes.set(self.obj.id, definition.id, 2026)

    def test_set_namespaced_value(self) -> None:
        namespace = self.namespaces.create("photo")
        definition = self.definitions.create(
            "year",
            AttributeType.NUMBER,
            namespace_id=namespace.id,
        )
        self.object_namespaces.assign(self.obj.id, namespace.id)

        attribute = self.object_attributes.set(self.obj.id, definition.id, 2026)

        self.assertEqual(attribute.value, 2026)
        self.assertIsNotNone(
            self.repos.object_attributes.get(self.obj.id, definition.id)
        )

    def test_set_free_value_does_not_require_namespace(self) -> None:
        definition = self.definitions.create("color", AttributeType.TEXT)

        attribute = self.object_attributes.set(self.obj.id, definition.id, "red")

        self.assertEqual(attribute.value, "red")

    def test_set_invalid_value_raises(self) -> None:
        definition = self.definitions.create("year", AttributeType.NUMBER)

        with self.assertRaises(AttributeValueError):
            self.object_attributes.set(self.obj.id, definition.id, "2026")

    def test_unset_removes_the_stored_value(self) -> None:
        definition = self.definitions.create("color", AttributeType.TEXT)
        self.object_attributes.set(self.obj.id, definition.id, "red")

        self.object_attributes.unset(self.obj.id, definition.id)

        self.assertIsNone(self.repos.object_attributes.get(self.obj.id, definition.id))

    def test_set_unknown_definition_raises(self) -> None:
        with self.assertRaises(NotFoundError):
            self.object_attributes.set(self.obj.id, Object("x").id, "red")


if __name__ == "__main__":
    unittest.main()
