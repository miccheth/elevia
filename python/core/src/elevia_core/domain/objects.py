"""Domain model for resources registered in Elevia."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

from elevia_core.errors import ObjectNameMissingError


def _validate_object_name(name: str) -> str:
    """Return the object name if it is a non-blank string."""
    if not isinstance(name, str) or not name.strip():
        raise ObjectNameMissingError("Object name must be a non-empty string.")
    return name


@dataclass(slots=True)
class Object:
    """A resource with an independent, stable identity.

    The name is only a label: different objects can share the same name.
    Renaming or changing the registered file preserves the identity.

    Attributes:
        name: Human-readable label, not necessarily unique.
        id: Stable identifier of the object.
    """

    name: str
    id: UUID = field(default_factory=uuid4, kw_only=True)

    def __post_init__(self) -> None:
        self.name = _validate_object_name(self.name)

    def rename(self, name: str) -> None:
        """Change the object label without changing its identity (R2)."""
        self.name = _validate_object_name(name)


@dataclass(slots=True)
class OSFileObject(Object):
    """An object created by importing an external file.

    Elevia stores a reference to the original file and never copies, moves,
    modifies, or deletes it (R6, R75, R78).

    Attributes:
        path: Registered location of the original file.
        is_available: Whether the file can currently be read (R4).
    """

    path: Path
    is_available: bool = True

    def __post_init__(self) -> None:
        Object.__post_init__(self)
        if isinstance(self.path, str):
            if self.path == "":
                raise ValueError("Registered file path must be a non-empty path.")
            self.path = Path(self.path)
        elif not isinstance(self.path, Path):
            raise TypeError("Registered file path must be a path.")

    def update_path(self, path: str | Path) -> None:
        """Replace the registered file path without changing identity (R3)."""
        if isinstance(path, str) and path == "":
            raise ValueError("Registered file path must be a non-empty path.")
        self.path = Path(path)

    def mark_unavailable(self) -> bool:
        """Mark the file as unavailable (R4, R77).

        Returns:
            True if the availability changed, False if it was already marked.
        """
        if not self.is_available:
            return False
        self.is_available = False
        return True

    def mark_available(self) -> bool:
        """Mark the file as available again (R4).

        Returns:
            True if the availability changed, False if it was already marked.
        """
        if self.is_available:
            return False
        self.is_available = True
        return True
