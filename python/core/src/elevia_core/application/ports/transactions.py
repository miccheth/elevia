"""Port for atomic modifications."""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Protocol


class TransactionManager(Protocol):
    """Coordinate atomic modifications.

    The context manager commits when it exits normally and rolls back when an
    exception leaves the block.
    """

    def begin(self) -> AbstractContextManager[None]: ...
