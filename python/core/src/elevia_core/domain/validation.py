"""Validation helpers shared by the domain model."""

from __future__ import annotations

import unicodedata

from elevia_core.errors import NameNotAllowedError

FORBIDDEN_NAME_CHARACTERS = frozenset('."\\*')
"""Characters that cannot appear in a tag, namespace, or attribute name."""


def validate_name(value: str) -> str:
    """Validate a tag, namespace, or attribute name.

    Names must be non-empty, must not contain ``.``, ``"``, ``\\``, ``*``,
    or control characters, and must not start or end with whitespace.

    Args:
        value: The name to validate.

    Returns:
        The validated name, unchanged.

    Raises:
        NameNotAllowedError: If the name violates any of the rules above.
    """
    if not isinstance(value, str) or value == "":
        raise NameNotAllowedError("Name must be a non-empty string.")

    if value != value.strip():
        raise NameNotAllowedError("Name cannot start or end with whitespace.")

    for character in value:
        if (
            character in FORBIDDEN_NAME_CHARACTERS
            or unicodedata.category(character) == "Cc"
        ):
            raise NameNotAllowedError(
                f"Name contains a forbidden character: {character!r}."
            )

    return value
