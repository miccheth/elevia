"""Core domain and application services for Elevia.

The package root re-exports the public errors and the structured search
criteria. :class:`EleviaCore` is imported lazily so that using the domain model
does not require the DuckDB adapter to be installed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from elevia_core.application.ports.search import (
    AttributeCriterion,
    ComparisonOperator,
    SearchCriteria,
    TagCriterion,
)
from elevia_core.errors import (
    AttributeDefinitionError,
    AttributeValueError,
    ConfirmationRequiredError,
    ConflictError,
    EleviaError,
    FileNotAccessibleError,
    NameNotAllowedError,
    NotFoundError,
    ObjectNameMissingError,
    ValidationError,
)

if TYPE_CHECKING:
    from elevia_core.core import EleviaCore

__all__ = [
    "AttributeCriterion",
    "AttributeDefinitionError",
    "AttributeValueError",
    "ComparisonOperator",
    "ConfirmationRequiredError",
    "ConflictError",
    "EleviaCore",
    "EleviaError",
    "FileNotAccessibleError",
    "NameNotAllowedError",
    "NotFoundError",
    "ObjectNameMissingError",
    "SearchCriteria",
    "TagCriterion",
    "ValidationError",
]


def __getattr__(name: str) -> object:
    """Resolve :class:`EleviaCore` on first access."""
    if name == "EleviaCore":
        from elevia_core.core import EleviaCore

        return EleviaCore
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
