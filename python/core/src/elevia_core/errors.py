"""Public errors raised by Elevia Core."""

from __future__ import annotations


class EleviaError(Exception):
    """Base class for every error raised by Elevia Core."""


class ValidationError(EleviaError, ValueError):
    """Base class for input that Elevia rejects.

    It also inherits from :class:`ValueError`, so callers can catch standard
    Python errors without importing Elevia-specific classes.
    """


class NameNotAllowedError(ValidationError):
    """A tag, namespace, or attribute name contains forbidden characters.

    This includes empty names, names with leading or trailing whitespace, and
    names containing dots, quotes, backslashes, asterisks, or control
    characters.
    """


class ObjectNameMissingError(ValidationError):
    """An object was created or renamed without a usable name."""


class AttributeDefinitionError(ValidationError):
    """An attribute definition is inconsistent with its declared type.

    For example, a primitive definition declares enum values, or an ENUM
    definition has no allowed values.
    """


class AttributeValueError(ValidationError):
    """A value does not match its attribute definition.

    The value may have the wrong type, fall outside the allowed values of an
    ENUM, or break the uniqueness rules of a LIST.
    """


class NotFoundError(EleviaError):
    """A requested object, tag, branch, namespace, or definition does not exist."""


class ConflictError(ValidationError):
    """An operation would break a uniqueness or structural rule.

    Examples include duplicate names, a second root branch for a tag, or
    moving a branch into one of its descendants.
    """


class ConfirmationRequiredError(EleviaError):
    """An operation changes an existing reference and needs user confirmation."""


class FileNotAccessibleError(EleviaError):
    """A file cannot be read at the given path."""


__all__ = [
    "AttributeDefinitionError",
    "AttributeValueError",
    "ConfirmationRequiredError",
    "ConflictError",
    "EleviaError",
    "FileNotAccessibleError",
    "NameNotAllowedError",
    "NotFoundError",
    "ObjectNameMissingError",
    "ValidationError",
]
