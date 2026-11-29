"""Tests for the attribute domain model."""

from __future__ import annotations

import unittest
from decimal import Decimal
from uuid import uuid4

from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    AttributeType,
    ObjectAttribute,
    ObjectNamespace,
)
from elevia_core.errors import (
    AttributeDefinitionError,
    AttributeValueError,
    NameNotAllowedError,
)


class AttributeNamespaceTests(unittest.TestCase):
    def test_rejects_invalid_names(self) -> None:
        for name in ("", " photo", "photo ", "a.b", "a*b"):
            with self.subTest(name=name), self.assertRaises(NameNotAllowedError):
                AttributeNamespace(name=name)

    def test_rename_preserves_identity(self) -> None:
        namespace = AttributeNamespace(name="photo")
        original_id = namespace.id
        namespace.rename("photo-meta")
        self.assertEqual(namespace.name, "photo-meta")
        self.assertEqual(namespace.id, original_id)

    def test_object_namespace_assignment_is_an_immutable_pair(self) -> None:
        assignment = ObjectNamespace(object_id=uuid4(), namespace_id=uuid4())
        self.assertEqual(
            assignment,
            ObjectNamespace(
                object_id=assignment.object_id,
                namespace_id=assignment.namespace_id,
            ),
        )


class AttributeDefinitionTests(unittest.TestCase):
    def test_rejects_invalid_key(self) -> None:
        with self.assertRaises(NameNotAllowedError):
            AttributeDefinition(key="a.b", value_type=AttributeType.TEXT)

    def test_primitive_definition_has_no_list_or_enum_metadata(self) -> None:
        definition = AttributeDefinition(key="year", value_type=AttributeType.NUMBER)
        self.assertIsNone(definition.element_type)
        self.assertIsNone(definition.enum_value_type)
        self.assertEqual(definition.allowed_values, ())

    def test_primitive_definition_rejects_list_metadata(self) -> None:
        with self.assertRaises(AttributeDefinitionError):
            AttributeDefinition(
                key="year",
                value_type=AttributeType.NUMBER,
                element_type=AttributeType.NUMBER,
            )

    def test_primitive_definition_rejects_allowed_values(self) -> None:
        with self.assertRaises(AttributeDefinitionError):
            AttributeDefinition(
                key="color",
                value_type=AttributeType.TEXT,
                allowed_values=("red",),
            )

    def test_list_definition_requires_primitive_element_type(self) -> None:
        for element_type in (None, AttributeType.LIST, AttributeType.ENUM):
            with (
                self.subTest(element_type=element_type),
                self.assertRaises(AttributeDefinitionError),
            ):
                AttributeDefinition(
                    key="tags",
                    value_type=AttributeType.LIST,
                    element_type=element_type,
                )

    def test_list_definition_rejects_enum_metadata(self) -> None:
        with self.assertRaises(AttributeDefinitionError):
            AttributeDefinition(
                key="tags",
                value_type=AttributeType.LIST,
                element_type=AttributeType.TEXT,
                enum_value_type=AttributeType.TEXT,
            )

    def test_enum_definition_requires_primitive_value_type_and_values(self) -> None:
        cases = (
            {"enum_value_type": None, "allowed_values": ("draft",)},
            {"enum_value_type": AttributeType.TEXT, "allowed_values": ()},
            {"enum_value_type": AttributeType.LIST, "allowed_values": ("draft",)},
        )
        for case in cases:
            with (
                self.subTest(case=case),
                self.assertRaises(AttributeDefinitionError),
            ):
                AttributeDefinition(
                    key="status",
                    value_type=AttributeType.ENUM,
                    **case,
                )

    def test_enum_values_must_match_the_declared_type(self) -> None:
        with self.assertRaises(AttributeValueError):
            AttributeDefinition(
                key="status",
                value_type=AttributeType.ENUM,
                enum_value_type=AttributeType.TEXT,
                allowed_values=("draft", 2),
            )

    def test_enum_values_must_be_unique_case_insensitively(self) -> None:
        with self.assertRaises(AttributeValueError):
            AttributeDefinition(
                key="status",
                value_type=AttributeType.ENUM,
                enum_value_type=AttributeType.TEXT,
                allowed_values=("draft", "Draft"),
            )

    def test_enum_values_accepts_list_input(self) -> None:
        definition = AttributeDefinition(
            key="status",
            value_type=AttributeType.ENUM,
            enum_value_type=AttributeType.TEXT,
            allowed_values=["draft", "approved"],
        )
        self.assertEqual(definition.allowed_values, ("draft", "approved"))


class AttributeValueValidationTests(unittest.TestCase):
    def test_text_values(self) -> None:
        definition = AttributeDefinition(key="color", value_type=AttributeType.TEXT)
        self.assertEqual(definition.validate_value("red"), "red")
        self.assertEqual(definition.validate_value(""), "")
        self.assertIsNone(definition.validate_value(None))
        with self.assertRaises(AttributeValueError):
            definition.validate_value(1)

    def test_number_values(self) -> None:
        definition = AttributeDefinition(key="year", value_type=AttributeType.NUMBER)
        self.assertEqual(definition.validate_value(2026), 2026)
        self.assertEqual(
            definition.validate_value(Decimal("2026.5")), Decimal("2026.5")
        )
        self.assertEqual(definition.validate_value(2026.0), 2026.0)
        for value in (True, "2026", float("nan"), Decimal("NaN")):
            with (
                self.subTest(value=value),
                self.assertRaises(AttributeValueError),
            ):
                definition.validate_value(value)

    def test_date_values(self) -> None:
        definition = AttributeDefinition(key="published", value_type=AttributeType.DATE)
        self.assertEqual(definition.validate_value("2026-11-29"), "2026-11-29")
        for value in (
            "2026-13-01",
            "2026-11-31",
            "29-11-2026",
            "2026-1-1",
            "2026-02-30",
        ):
            with (
                self.subTest(value=value),
                self.assertRaises(AttributeValueError),
            ):
                definition.validate_value(value)

    def test_boolean_values(self) -> None:
        definition = AttributeDefinition(key="active", value_type=AttributeType.BOOLEAN)
        self.assertIs(definition.validate_value(True), True)
        for value in (1, 0, "true"):
            with (
                self.subTest(value=value),
                self.assertRaises(AttributeValueError),
            ):
                definition.validate_value(value)

    def test_enum_values_are_matched_case_insensitively_for_text(self) -> None:
        definition = AttributeDefinition(
            key="status",
            value_type=AttributeType.ENUM,
            enum_value_type=AttributeType.TEXT,
            allowed_values=("draft", "approved"),
        )
        self.assertEqual(definition.validate_value("DRAFT"), "DRAFT")
        self.assertEqual(definition.validate_value("approved"), "approved")
        with self.assertRaises(AttributeValueError):
            definition.validate_value("archived")

    def test_list_values_are_normalised_and_keep_order(self) -> None:
        definition = AttributeDefinition(
            key="keywords",
            value_type=AttributeType.LIST,
            element_type=AttributeType.TEXT,
        )
        self.assertEqual(definition.validate_value(["b", "a"]), ("b", "a"))
        self.assertEqual(definition.validate_value(("b", "a")), ("b", "a"))
        self.assertEqual(definition.validate_value([]), ())

    def test_list_values_must_be_unique_case_insensitively(self) -> None:
        definition = AttributeDefinition(
            key="keywords",
            value_type=AttributeType.LIST,
            element_type=AttributeType.TEXT,
        )
        with self.assertRaises(AttributeValueError):
            definition.validate_value(["draft", "Draft"])

    def test_list_values_reject_null_elements(self) -> None:
        definition = AttributeDefinition(
            key="keys",
            value_type=AttributeType.LIST,
            element_type=AttributeType.TEXT,
        )
        with self.assertRaises(AttributeValueError):
            definition.validate_value(["draft", None])

    def test_list_values_reject_scalars(self) -> None:
        definition = AttributeDefinition(
            key="keys",
            value_type=AttributeType.LIST,
            element_type=AttributeType.TEXT,
        )
        with self.assertRaises(AttributeValueError):
            definition.validate_value("draft")


class ObjectAttributeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.definition = AttributeDefinition(
            key="year",
            value_type=AttributeType.NUMBER,
        )
        self.object_id = uuid4()

    def test_create_validates_and_keeps_definition_reference(self) -> None:
        attribute = ObjectAttribute.create(self.object_id, self.definition, 2026)
        self.assertEqual(attribute.object_id, self.object_id)
        self.assertEqual(attribute.definition_id, self.definition.id)
        self.assertEqual(attribute.value, 2026)
        self.assertFalse(attribute.is_null)

    def test_unset_restores_null(self) -> None:
        attribute = ObjectAttribute.create(self.object_id, self.definition, 2026)
        self.assertIsNone(attribute.unset(self.definition).value)
        self.assertTrue(attribute.unset(self.definition).is_null)

    def test_validate_rejects_a_different_definition(self) -> None:
        attribute = ObjectAttribute.create(self.object_id, self.definition, 2026)
        other = AttributeDefinition(key="amount", value_type=AttributeType.NUMBER)
        with self.assertRaises(AttributeValueError):
            attribute.validate(other)

    def test_validate_rejects_an_inconsistent_value(self) -> None:
        attribute = ObjectAttribute(
            object_id=self.object_id,
            definition_id=self.definition.id,
            value="2026",  # type: ignore[arg-type]
        )
        with self.assertRaises(AttributeValueError):
            attribute.validate(self.definition)


if __name__ == "__main__":
    unittest.main()
