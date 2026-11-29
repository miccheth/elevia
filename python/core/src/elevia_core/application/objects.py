"""Application services for objects and imported files."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from elevia_core.application.ports.filesystem import FileSystem
from elevia_core.application.ports.repositories import (
    BranchRepository,
    ObjectAttributeRepository,
    ObjectNamespaceRepository,
    ObjectRepository,
    TaggingRepository,
    TagRepository,
)
from elevia_core.application.ports.transactions import TransactionManager
from elevia_core.application.tagging import find_untagged_root
from elevia_core.domain.objects import Object, OSFileObject
from elevia_core.domain.tags import Tagging
from elevia_core.errors import (
    ConfirmationRequiredError,
    FileNotAccessibleError,
    NotFoundError,
    ValidationError,
)


class ObjectService:
    """Manage objects, registered paths, and removal (R1–R7)."""

    def __init__(
        self,
        objects: ObjectRepository,
        taggings: TaggingRepository,
        object_namespaces: ObjectNamespaceRepository,
        object_attributes: ObjectAttributeRepository,
        transactions: TransactionManager,
    ) -> None:
        self._objects = objects
        self._taggings = taggings
        self._object_namespaces = object_namespaces
        self._object_attributes = object_attributes
        self._transactions = transactions

    def get(self, object_id: UUID) -> Object:
        """Return the object or raise :class:`NotFoundError`."""
        obj = self._objects.get(object_id)
        if obj is None:
            raise NotFoundError(f"Object {object_id} does not exist.")
        return obj

    def rename(self, object_id: UUID, name: str) -> Object:
        """Rename an object without changing its identity or associations (R2)."""
        obj = self.get(object_id)
        obj.rename(name)

        with self._transactions.begin():
            self._objects.save(obj)

        return obj

    def update_file_path(
        self,
        object_id: UUID,
        path: str | Path,
        *,
        confirmed: bool = False,
    ) -> OSFileObject:
        """Replace the registered file path of an imported object (R3).

        The change requires explicit user confirmation.

        Raises:
            ConfirmationRequiredError: If ``confirmed`` is false.
            ValidationError: If the object is not an ``OSFileObject``.
        """
        obj = self.get(object_id)
        if not isinstance(obj, OSFileObject):
            raise ValidationError("Only imported files have a registered path.")
        if not confirmed:
            raise ConfirmationRequiredError(
                "Updating a registered file path requires user confirmation."
            )

        obj.update_path(path)

        with self._transactions.begin():
            self._objects.save(obj)

        return obj

    def remove(self, object_id: UUID) -> None:
        """Remove an object and its Elevia data, never the original file (R5, R7).

        Taggings, namespace assignments, and attribute values are deleted with
        the object (R48).
        """
        self.get(object_id)

        with self._transactions.begin():
            self._object_attributes.delete_for_object(object_id)
            self._object_namespaces.delete_for_object(object_id)
            self._taggings.delete_for_object(object_id)
            self._objects.delete(object_id)


class OSFileObjectService:
    """Import external files and track their availability (R75–R78)."""

    def __init__(
        self,
        objects: ObjectRepository,
        tags: TagRepository,
        branches: BranchRepository,
        taggings: TaggingRepository,
        filesystem: FileSystem,
        transactions: TransactionManager,
    ) -> None:
        self._objects = objects
        self._tags = tags
        self._branches = branches
        self._taggings = taggings
        self._filesystem = filesystem
        self._transactions = transactions

    def import_file(
        self,
        name: str,
        path: str | Path,
        branch_id: UUID | None = None,
    ) -> OSFileObject:
        """Register a reference to an external file without copying it (R75).

        Args:
            name: Label of the new object.
            path: Location of the original file.
            branch_id: Destination branch, or ``None`` for ``Untagged`` (R1).

        Raises:
            FileNotAccessibleError: If the file is missing or not a regular file.
            NotFoundError: If the destination branch does not exist.
        """
        file_path = Path(path)
        if not (
            self._filesystem.file_exists(file_path)
            and self._filesystem.is_regular_file(file_path)
        ):
            raise FileNotAccessibleError(f"File {file_path} is not accessible.")

        obj = OSFileObject(name=name, path=file_path)

        with self._transactions.begin():
            if branch_id is None:
                _, branch = find_untagged_root(self._tags, self._branches)
            else:
                branch = self._branches.get(branch_id)
                if branch is None:
                    raise NotFoundError(f"Branch {branch_id} does not exist.")

            self._objects.add(obj)
            self._taggings.add(Tagging(object_id=obj.id, branch_id=branch.id))

        return obj

    def check_availability(self, object_id: UUID) -> bool:
        """Check the file at the registered path and update availability (R4).

        Returns:
            ``True`` if the file is currently available.

        Raises:
            NotFoundError: If the object does not exist.
            ValidationError: If the object is not an ``OSFileObject``.
        """
        obj = self._objects.get(object_id)
        if obj is None:
            raise NotFoundError(f"Object {object_id} does not exist.")
        if not isinstance(obj, OSFileObject):
            raise ValidationError("Only imported files have an availability state.")

        available = self._filesystem.file_exists(
            obj.path
        ) and self._filesystem.is_regular_file(obj.path)

        changed = obj.mark_available() if available else obj.mark_unavailable()
        if changed:
            with self._transactions.begin():
                self._objects.save(obj)

        return available


__all__ = ["OSFileObjectService", "ObjectService"]
