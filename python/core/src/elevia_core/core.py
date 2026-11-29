"""Public composition root for Elevia Core."""

from __future__ import annotations

from pathlib import Path

from elevia_core.application.attributes import (
    AttributeDefinitionService,
    AttributeNamespaceService,
    ObjectAttributeService,
    ObjectNamespaceService,
)
from elevia_core.application.objects import ObjectService, OSFileObjectService
from elevia_core.application.ports.filesystem import FileSystem
from elevia_core.application.preview import PreviewService
from elevia_core.application.search import SearchService
from elevia_core.application.tagging import TaggingService
from elevia_core.application.tags import BranchService, TagService
from elevia_core.application.tree import TagBranchTreeService
from elevia_core.infrastructure.duckdb.database import DuckDBDatabase
from elevia_core.infrastructure.duckdb.repositories import (
    DuckDBAttributeDefinitionRepository,
    DuckDBBranchRepository,
    DuckDBNamespaceRepository,
    DuckDBObjectAttributeRepository,
    DuckDBObjectNamespaceRepository,
    DuckDBObjectRepository,
    DuckDBTaggingRepository,
    DuckDBTagRepository,
)
from elevia_core.infrastructure.duckdb.search import DuckDBSearchAdapter
from elevia_core.infrastructure.duckdb.transactions import DuckDBTransactionManager
from elevia_core.infrastructure.filesystem import LocalFileSystem
from elevia_core.infrastructure.paths import default_database_path


class EleviaCore:
    """Compose services, repositories, and adapters over one database.

    The constructor wires concrete DuckDB adapters. Application services are
    exposed as attributes so CLI and Desktop code can call them directly.
    """

    def __init__(
        self,
        database: DuckDBDatabase,
        filesystem: FileSystem | None = None,
    ) -> None:
        self._database = database
        connection = database.connection
        transactions = DuckDBTransactionManager(connection)

        objects_repo = DuckDBObjectRepository(connection)
        tags_repo = DuckDBTagRepository(connection)
        branches_repo = DuckDBBranchRepository(connection)
        taggings_repo = DuckDBTaggingRepository(connection)
        namespaces_repo = DuckDBNamespaceRepository(connection)
        object_namespaces_repo = DuckDBObjectNamespaceRepository(connection)
        definitions_repo = DuckDBAttributeDefinitionRepository(connection)
        object_attributes_repo = DuckDBObjectAttributeRepository(connection)

        self.filesystem = filesystem or LocalFileSystem()

        self.tags = TagService(
            tags=tags_repo,
            branches=branches_repo,
            taggings=taggings_repo,
            transactions=transactions,
        )
        self.branches = BranchService(
            tags=tags_repo,
            branches=branches_repo,
            taggings=taggings_repo,
            transactions=transactions,
        )
        self.taggings = TaggingService(
            objects=objects_repo,
            tags=tags_repo,
            branches=branches_repo,
            taggings=taggings_repo,
            transactions=transactions,
        )
        self.objects = ObjectService(
            objects=objects_repo,
            taggings=taggings_repo,
            object_namespaces=object_namespaces_repo,
            object_attributes=object_attributes_repo,
            transactions=transactions,
        )
        self.imported_files = OSFileObjectService(
            objects=objects_repo,
            tags=tags_repo,
            branches=branches_repo,
            taggings=taggings_repo,
            filesystem=self.filesystem,
            transactions=transactions,
        )
        self.namespaces = AttributeNamespaceService(
            namespaces=namespaces_repo,
            definitions=definitions_repo,
            object_namespaces=object_namespaces_repo,
            object_attributes=object_attributes_repo,
            transactions=transactions,
        )
        self.object_namespaces = ObjectNamespaceService(
            objects=objects_repo,
            namespaces=namespaces_repo,
            object_namespaces=object_namespaces_repo,
            transactions=transactions,
        )
        self.definitions = AttributeDefinitionService(
            definitions=definitions_repo,
            namespaces=namespaces_repo,
            object_attributes=object_attributes_repo,
            transactions=transactions,
        )
        self.object_attributes = ObjectAttributeService(
            objects=objects_repo,
            definitions=definitions_repo,
            object_namespaces=object_namespaces_repo,
            object_attributes=object_attributes_repo,
            transactions=transactions,
        )
        self.tree = TagBranchTreeService(
            tags=tags_repo,
            branches=branches_repo,
        )
        self.preview = PreviewService(
            objects=objects_repo,
            tags=tags_repo,
            branches=branches_repo,
            taggings=taggings_repo,
            namespaces=namespaces_repo,
            definitions=definitions_repo,
            object_namespaces=object_namespaces_repo,
            object_attributes=object_attributes_repo,
        )
        self.search = SearchService(
            search=DuckDBSearchAdapter(connection),
            namespaces=namespaces_repo,
            definitions=definitions_repo,
        )

    @classmethod
    def open(
        cls,
        path: str | Path | None = None,
        filesystem: FileSystem | None = None,
    ) -> EleviaCore:
        """Open a core instance on a DuckDB database path.

        Args:
            path: Database file. ``None`` uses the per-user default location;
                ``":memory:"`` keeps everything in RAM.
            filesystem: Filesystem adapter, defaulting to the local filesystem.
        """
        database_path = default_database_path() if path is None else path
        return cls(DuckDBDatabase(database_path), filesystem=filesystem)

    @property
    def database_path(self) -> Path:
        """File backing the database, or ``Path(':memory:')`` in memory mode."""
        return self._database.path

    def close(self) -> None:
        """Close the underlying database connection."""
        self._database.close()


__all__ = ["EleviaCore"]
