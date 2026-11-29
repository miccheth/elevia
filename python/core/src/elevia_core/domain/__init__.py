"""Elevia Core domain model.

The domain contains rules that can be evaluated without databases,
filesystems, or user interfaces.
"""

from elevia_core.domain.attributes import (
    PRIMITIVE_ATTRIBUTE_TYPES,
    AttributeDefinition,
    AttributeNamespace,
    AttributeType,
    AttributeValue,
    ObjectAttribute,
    ObjectNamespace,
    PrimitiveValue,
)
from elevia_core.domain.objects import Object, OSFileObject
from elevia_core.domain.tags import UNTAGGED_TAG_NAME, Branch, Tag, Tagging

__all__ = [
    "PRIMITIVE_ATTRIBUTE_TYPES",
    "UNTAGGED_TAG_NAME",
    "AttributeDefinition",
    "AttributeNamespace",
    "AttributeType",
    "AttributeValue",
    "Branch",
    "OSFileObject",
    "Object",
    "ObjectAttribute",
    "ObjectNamespace",
    "PrimitiveValue",
    "Tag",
    "Tagging",
]
