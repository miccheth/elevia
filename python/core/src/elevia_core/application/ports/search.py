"""Structured search criteria and the search port.

The CLI parses text into these criteria and Desktop builds them from its
interface. Adapters translate the criteria into their own query language.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from elevia_core.domain.attributes import AttributeValue
from elevia_core.domain.objects import Object
from elevia_core.domain.validation import validate_name
from elevia_core.errors import ValidationError


class ComparisonOperator(StrEnum):
    """Comparison operators allowed in attribute criteria (R56)."""

    EQUAL = "="
    NOT_EQUAL = "!="
    GREATER = ">"
    LESS = "<"
    GREATER_OR_EQUAL = ">="
    LESS_OR_EQUAL = "<="


@dataclass(frozen=True, slots=True)
class TagCriterion:
    """A tag path such as ``Ferrari`` or ``Work.Ferrari`` (R50–R54).

    The last component identifies the tag of the matching branch. Earlier
    components match its ancestors by tag name, starting from any root. Results
    include assignments to descendant branches.
    """

    path: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", tuple(self.path))
        if not self.path:
            raise ValidationError("A tag criterion requires at least one component.")
        if self.path == ("*",):
            return
        for component in self.path:
            validate_name(component)

    @classmethod
    def any(cls) -> TagCriterion:
        """Return the ``tag:*`` criterion that matches every object (R54)."""
        return cls(path=("*",))

    @classmethod
    def from_string(cls, value: str) -> TagCriterion:
        """Parse a dotted tag path such as ``Work.Ferrari`` or ``*``."""
        if not isinstance(value, str) or value == "":
            raise ValidationError("Tag path must be a non-empty string.")
        return cls(path=tuple(value.split(".")))


@dataclass(frozen=True, slots=True)
class AttributeCriterion:
    """A filter on one attribute (R55–R60).

    ``namespace`` is ``None`` for a free attribute. ``value`` may be ``None``
    to compare against ``NULL``.
    """

    key: str
    operator: ComparisonOperator = ComparisonOperator.EQUAL
    namespace: str | None = None
    value: AttributeValue | None = None

    def __post_init__(self) -> None:
        validate_name(self.key)
        if self.namespace is not None:
            validate_name(self.namespace)
        object.__setattr__(self, "operator", ComparisonOperator(self.operator))


@dataclass(frozen=True, slots=True)
class SearchCriteria:
    """Criteria combined with logical AND.

    An empty ``attributes`` tuple means no attribute filter.
    """

    tag: TagCriterion | None = None
    attributes: tuple[AttributeCriterion, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", tuple(self.attributes))


class SearchAdapter(Protocol):
    """Execute structured criteria against a storage engine."""

    def search(self, criteria: SearchCriteria) -> Sequence[Object]: ...


__all__ = [
    "AttributeCriterion",
    "ComparisonOperator",
    "SearchAdapter",
    "SearchCriteria",
    "TagCriterion",
]
