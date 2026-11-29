"""Domain model for attribute namespaces, definitions, and values."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import cast
from uuid import UUID, uuid4

from elevia_core.domain.validation import validate_name
from elevia_core.errors import (
    AttributeDefinitionError,
    AttributeValueError,
)


class AttributeType(StrEnum):
    """Kinds of attribute declared in the metadata schema."""

    TEXT = "TEXT"
    NUMBER = "NUMBER"
    DATE = "DATE"
    BOOLEAN = "BOOLEAN"
    LIST = "LIST"
    ENUM = "ENUM"


PRIMITIVE_ATTRIBUTE_TYPES = frozenset(
    {
        AttributeType.TEXT,
        AttributeType.NUMBER,
        AttributeType.DATE,
        AttributeType.BOOLEAN,
    }
)
"""Types that can hold a single value or be the element type of a list."""

type PrimitiveValue = str | int | float | Decimal | bool
"""A value of a primitive attribute type."""

type AttributeValue = PrimitiveValue | tuple[PrimitiveValue, ...]
"""A stored attribute value, including the elements of a list."""

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_primitive(value: object, value_type: AttributeType) -> PrimitiveValue:
    """Validate a single value against a primitive attribute type.

    Args:
        value: The value to validate.
        value_type: One of the primitive attribute types.

    Returns:
        The validated value, unchanged.

    Raises:
        AttributeValueError: If the value does not match the type.
    """
    if value_type is AttributeType.TEXT:
        if not isinstance(value, str):
            raise AttributeValueError("TEXT values must be strings.")
    elif value_type is AttributeType.NUMBER:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise AttributeValueError("NUMBER values must be int, float, or Decimal.")
        if isinstance(value, float) and not math.isfinite(value):
            raise AttributeValueError("NUMBER values must be finite.")
        if isinstance(value, Decimal) and not value.is_finite():
            raise AttributeValueError("NUMBER values must be finite.")
    elif value_type is AttributeType.DATE:
        if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
            raise AttributeValueError("DATE values must use the YYYY-MM-DD format.")
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise AttributeValueError(
                "DATE value is not a valid calendar date."
            ) from error
    elif value_type is AttributeType.BOOLEAN:
        if not isinstance(value, bool):
            raise AttributeValueError("BOOLEAN values must be True or False.")
    else:
        raise AttributeValueError(f"{value_type} is not a primitive attribute type.")

    return cast(PrimitiveValue, value)


def _values_match(
    left: PrimitiveValue, right: PrimitiveValue, value_type: AttributeType
) -> bool:
    """Compare two values, ignoring case for text (R47, R72)."""
    if value_type is AttributeType.TEXT:
        return str(left).casefold() == str(right).casefold()
    return left == right


def _ensure_unique(
    values: tuple[PrimitiveValue, ...],
    value_type: AttributeType,
    label: str,
) -> None:
    """Raise if values contain duplicates under case-insensitive comparison."""
    for index, value in enumerate(values):
        for previous in values[:index]:
            if _values_match(value, previous, value_type):
                raise AttributeValueError(f"{label} must be unique.")


@dataclass(slots=True)
class AttributeNamespace:
    """A context that groups attribute definitions (R33–R36).

    A namespace is independent of any tag with a similar name.

    Attributes:
        name: Unique, case-insensitive name of the namespace.
        id: Stable identifier of the namespace.
    """

    name: str
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.name = validate_name(self.name)

    def rename(self, name: str) -> None:
        """Change the namespace name without breaking stored values (R36)."""
        self.name = validate_name(name)


@dataclass(frozen=True, slots=True)
class ObjectNamespace:
    """Assignment of a namespace to an object as a whole (R34, R43)."""

    object_id: UUID
    namespace_id: UUID


@dataclass(slots=True)
class AttributeDefinition:
    """The type and allowed values of an attribute (R37–R41).

    A definition either belongs to a namespace or is free. ``LIST`` declares
    one primitive ``element_type``. ``ENUM`` declares a primitive
    ``enum_value_type`` and a non-empty list of ``allowed_values``. Primitive
    definitions do not declare either.

    Attributes:
        key: Property name, unique within its namespace or among free keys.
        value_type: The declared ``AttributeType``.
        id: Stable identifier of the definition.
        namespace_id: Owning namespace, or ``None`` for a free attribute.
        element_type: Primitive type of the elements of a ``LIST``.
        enum_value_type: Primitive type of the allowed values of an ``ENUM``.
        allowed_values: Permitted values of an ``ENUM``.
    """

    key: str
    value_type: AttributeType
    id: UUID = field(default_factory=uuid4)
    namespace_id: UUID | None = None
    element_type: AttributeType | None = None
    enum_value_type: AttributeType | None = None
    allowed_values: tuple[PrimitiveValue, ...] = ()

    def __post_init__(self) -> None:
        self.key = validate_name(self.key)
        self.value_type = AttributeType(self.value_type)

        if self.element_type is not None:
            self.element_type = AttributeType(self.element_type)
        if self.enum_value_type is not None:
            self.enum_value_type = AttributeType(self.enum_value_type)

        if isinstance(self.allowed_values, list):
            self.allowed_values = tuple(self.allowed_values)

        if self.value_type is AttributeType.LIST:
            self._validate_list_definition()
        elif self.value_type is AttributeType.ENUM:
            self._validate_enum_definition()
        else:
            self._validate_primitive_definition()

    def _validate_primitive_definition(self) -> None:
        """Ensure a primitive definition declares no list or enum metadata."""
        if (
            self.element_type is not None
            or self.enum_value_type is not None
            or self.allowed_values
        ):
            raise AttributeDefinitionError(
                f"{self.value_type} definitions cannot declare list or enum metadata."
            )

    def _validate_list_definition(self) -> None:
        """Ensure a LIST definition declares one primitive element type."""
        if self.element_type not in PRIMITIVE_ATTRIBUTE_TYPES:
            raise AttributeDefinitionError(
                "LIST definitions require a primitive element type."
            )
        if self.enum_value_type is not None or self.allowed_values:
            raise AttributeDefinitionError(
                "LIST definitions cannot declare enum metadata."
            )

    def _validate_enum_definition(self) -> None:
        """Ensure an ENUM definition has typed, unique, allowed values (R38)."""
        if self.enum_value_type not in PRIMITIVE_ATTRIBUTE_TYPES:
            raise AttributeDefinitionError(
                "ENUM definitions require a primitive value type."
            )
        if self.element_type is not None:
            raise AttributeDefinitionError(
                "ENUM definitions cannot declare an element type."
            )
        if not self.allowed_values:
            raise AttributeDefinitionError(
                "ENUM definitions require at least one allowed value."
            )

        validated_values = tuple(
            _validate_primitive(value, self.enum_value_type)
            for value in self.allowed_values
        )
        _ensure_unique(validated_values, self.enum_value_type, "Allowed values")
        self.allowed_values = validated_values

    def validate_value(self, value: AttributeValue | None) -> AttributeValue | None:
        """Validate a value against this definition (R45–R47).

        ``None`` is always accepted and represents an unset attribute. A list
        value is normalised to a tuple that preserves element order.

        Args:
            value: The value to validate.

        Returns:
            The validated value, with lists normalised to tuples.

        Raises:
            AttributeValueError: If the value does not match the
                definition's type, allowed values, or uniqueness rules.
        """
        if value is None:
            return None

        if self.value_type is AttributeType.LIST:
            if not isinstance(value, (tuple, list)):
                raise AttributeValueError("LIST values must be a list or tuple.")
            if self.element_type is None:
                raise AttributeValueError("LIST definition has no element type.")
            elements = tuple(
                _validate_primitive(element, self.element_type) for element in value
            )
            _ensure_unique(elements, self.element_type, "List elements")
            return elements

        if self.value_type is AttributeType.ENUM:
            if self.enum_value_type is None:
                raise AttributeValueError("ENUM definition has no value type.")
            primitive = _validate_primitive(value, self.enum_value_type)
            if not any(
                _values_match(primitive, allowed, self.enum_value_type)
                for allowed in self.allowed_values
            ):
                raise AttributeValueError(
                    "Value is not one of the allowed values of the ENUM definition."
                )
            return primitive

        return _validate_primitive(value, self.value_type)

    def validate_lookup_value(self, value: AttributeValue) -> None:
        """Validate a value used in an attribute filter (R56).

        For a ``LIST`` definition the filter compares against one element, so
        the value must match the declared element type. For other definitions
        the value is validated as a normal stored value.

        Raises:
            AttributeValueError: If the value does not match the definition.
        """
        if self.value_type is AttributeType.LIST:
            if self.element_type is None:
                raise AttributeValueError("LIST definition has no element type.")
            _validate_primitive(value, self.element_type)
            return

        self.validate_value(value)


@dataclass(frozen=True, slots=True)
class ObjectAttribute:
    """A value associated with an object through a definition (R42–R49).

    An object has at most one stored value per definition (R45). Use
    :meth:`create` to validate a value against its definition.

    Attributes:
        object_id: Identifier of the object that owns the value.
        definition_id: Identifier of the definition that describes the value.
        value: The stored value, or ``None`` when the attribute is unset.
    """

    object_id: UUID
    definition_id: UUID
    value: AttributeValue | None = None

    @classmethod
    def create(
        cls,
        object_id: UUID,
        definition: AttributeDefinition,
        value: AttributeValue | None = None,
    ) -> ObjectAttribute:
        """Create an attribute value validated against its definition."""
        return cls(
            object_id=object_id,
            definition_id=definition.id,
            value=definition.validate_value(value),
        )

    @property
    def is_null(self) -> bool:
        """Whether the attribute is unset (R46)."""
        return self.value is None

    def validate(self, definition: AttributeDefinition) -> None:
        """Revalidate the stored value against ``definition``.

        Raises:
            AttributeValueError: If the definition does not match or the
                stored value is no longer valid.
        """
        if definition.id != self.definition_id:
            raise AttributeValueError(
                "Attribute value does not belong to the given definition."
            )
        definition.validate_value(self.value)

    def with_value(
        self,
        definition: AttributeDefinition,
        value: AttributeValue | None,
    ) -> ObjectAttribute:
        """Return a new instance with another validated value."""
        return ObjectAttribute.create(self.object_id, definition, value)

    def unset(self, definition: AttributeDefinition) -> ObjectAttribute:
        """Return a new instance with the value restored to ``NULL`` (R46)."""
        return self.with_value(definition, None)
