"""Domain model for tags, branches, and taggings."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID, uuid4

from elevia_core.domain.validation import validate_name
from elevia_core.errors import ValidationError

UNTAGGED_TAG_NAME = "Untagged"
"""Name of the built-in tag assigned when an object has no other tagging."""


@dataclass(slots=True)
class Tag:
    """Stable identity of a concept.

    Tag names are unique and case-insensitive (R8). The same tag can appear
    in several branches, in different contexts (R20).

    Attributes:
        name: Unique, case-insensitive label of the concept.
        id: Stable identifier of the tag.
        is_system: Whether the tag is built in and cannot be renamed or deleted.
    """

    name: str
    id: UUID = field(default_factory=uuid4)
    is_system: bool = False

    def __post_init__(self) -> None:
        self.name = validate_name(self.name)

    @classmethod
    def untagged(cls, tag_id: UUID | None = None) -> Tag:
        """Create the built-in ``Untagged`` system tag (R13)."""
        return cls(
            name=UNTAGGED_TAG_NAME,
            id=tag_id if tag_id is not None else uuid4(),
            is_system=True,
        )

    def rename(self, name: str) -> None:
        """Change the tag name without breaking its branches (R10).

        System tags cannot be renamed (R14).

        Raises:
            ValidationError: If the tag is a system tag.
            NameNotAllowedError: If the new name is not valid.
        """
        if self.is_system:
            raise ValidationError("System tags cannot be renamed.")
        self.name = validate_name(name)


@dataclass(slots=True)
class Branch:
    """A contextual location that references exactly one tag.

    A branch with ``parent_id = None`` is a root branch (R17). From another
    perspective, a branch can only occur once under the same parent (R19).

    Attributes:
        tag_id: Identifier of the tag used in this context.
        id: Stable identifier of the branch.
        parent_id: Identifier of the parent branch, or ``None`` for a root.
    """

    tag_id: UUID
    id: UUID = field(default_factory=uuid4)
    parent_id: UUID | None = None

    @property
    def is_root(self) -> bool:
        """Whether the branch has no parent (R17)."""
        return self.parent_id is None

    def move_to(self, parent_id: UUID | None) -> None:
        """Move the branch while preserving its identity (R22).

        Cycle detection requires the whole branch tree and belongs to the
        application services, so it is not performed here.

        Args:
            parent_id: Identifier of the new parent, or ``None`` to make the
                branch a root.
        """
        self.parent_id = parent_id


@dataclass(frozen=True, slots=True)
class Tagging:
    """Assignment of an object to a branch.

    The pair ``(object_id, branch_id)`` is unique (R25). Assigning an object
    to several branches does not duplicate the object (R27).

    Attributes:
        object_id: Identifier of the assigned object.
        branch_id: Identifier of the branch the object is assigned to.
    """

    object_id: UUID
    branch_id: UUID
