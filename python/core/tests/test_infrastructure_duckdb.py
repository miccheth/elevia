"""Integration tests for the DuckDB infrastructure and public core API."""

from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from elevia_core.application.ports.search import (
    AttributeCriterion,
    ComparisonOperator,
    SearchCriteria,
    TagCriterion,
)
from elevia_core.core import EleviaCore
from elevia_core.domain.attributes import AttributeType
from elevia_core.domain.objects import OSFileObject
from elevia_core.domain.tags import Tag, Tagging
from elevia_core.errors import NotFoundError, ValidationError
from elevia_core.infrastructure.duckdb.database import DuckDBDatabase
from elevia_core.infrastructure.duckdb.repositories import (
    DuckDBObjectAttributeRepository,
    DuckDBObjectRepository,
    DuckDBTagRepository,
    encode_value,
)
from elevia_core.infrastructure.duckdb.seed import seed_untagged
from elevia_core.infrastructure.duckdb.transactions import DuckDBTransactionManager


class CoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.core = EleviaCore.open(":memory:")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.core.close)

    def _file(self, name: str) -> Path:
        path = Path(self.directory.name) / name
        path.write_text("content", encoding="utf-8")
        return path

    def _import(self, name: str, branch_id=None):
        return self.core.imported_files.import_file(
            name,
            self._file(f"{name}.txt"),
            branch_id,
        )


class SeedAndTreeTests(CoreTestCase):
    def test_seed_creates_untagged_root(self) -> None:
        roots = self.core.tree.build()

        self.assertTrue(any(node.tag.name == "Untagged" for node in roots))
        untagged = next(node for node in roots if node.tag.name == "Untagged")
        self.assertTrue(untagged.tag.is_system)
        self.assertTrue(untagged.branch.is_root)

    def test_seed_is_idempotent(self) -> None:
        database = DuckDBDatabase()
        self.addCleanup(database.close)
        seed_untagged(database.connection)
        seed_untagged(database.connection)
        count = database.connection.execute(
            "SELECT count(*) FROM tags WHERE name = 'Untagged'"
        ).fetchone()
        self.assertEqual(count[0], 1)

    def test_tree_orders_roots_and_children_by_tag_name(self) -> None:
        work = self.core.tags.create("Work")
        interests = self.core.tags.create("Interests")
        ferrari = self.core.tags.create("Ferrari")
        work_root = self.core.tree.build()
        work_branch = next(node for node in work_root if node.tag.id == work.id)
        self.core.branches.create(ferrari.id, work_branch.branch.id)

        roots = self.core.tree.build()
        names = [node.tag.name for node in roots]
        self.assertEqual(names, sorted(names, key=str.casefold))
        self.assertTrue(any(node.tag.id == interests.id for node in roots))


class SearchTests(CoreTestCase):
    def test_tag_search_includes_descendants(self) -> None:
        work = self.core.tags.create("Work")
        ferrari = self.core.tags.create("Ferrari")
        contracts = self.core.tags.create("Contracts")
        work_root = next(
            node for node in self.core.tree.build() if node.tag.id == work.id
        ).branch
        ferrari_branch = self.core.branches.create(ferrari.id, work_root.id)
        contracts_branch = self.core.branches.create(contracts.id, ferrari_branch.id)
        obj = self._import("doc", contracts_branch.id)

        results = self.core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("Work.Ferrari"))
        )

        self.assertEqual([item.id for item in results], [obj.id])

    def test_tag_search_distinguishes_contexts(self) -> None:
        work = self.core.tags.create("Work")
        interests = self.core.tags.create("Interests")
        ferrari = self.core.tags.create("Ferrari")
        roots = {node.tag.id: node.branch for node in self.core.tree.build()}
        work_ferrari = self.core.branches.create(ferrari.id, roots[work.id].id)
        interests_ferrari = self.core.branches.create(
            ferrari.id, roots[interests.id].id
        )
        work_obj = self._import("work", work_ferrari.id)
        interests_obj = self._import("interests", interests_ferrari.id)

        any_ferrari = self.core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("Ferrari"))
        )
        work_only = self.core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("Work.Ferrari"))
        )

        self.assertEqual(
            {item.id for item in any_ferrari},
            {work_obj.id, interests_obj.id},
        )
        self.assertEqual([item.id for item in work_only], [work_obj.id])

    def test_tag_wildcard_matches_all_objects(self) -> None:
        first = self._import("first")
        second = self._import("second")

        results = self.core.search.search(
            SearchCriteria(tag=TagCriterion.from_string("*"))
        )

        self.assertEqual({item.id for item in results}, {first.id, second.id})

    def test_free_text_filter_is_case_insensitive(self) -> None:
        definition = self.core.definitions.create("color", AttributeType.TEXT)
        first = self._import("first")
        second = self._import("second")
        self.core.object_attributes.set(first.id, definition.id, "Red")
        self.core.object_attributes.set(second.id, definition.id, "blue")

        results = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="color",
                        operator=ComparisonOperator.EQUAL,
                        value="red",
                    ),
                )
            )
        )

        self.assertEqual([item.id for item in results], [first.id])

    def test_namespaced_filter_and_ordering(self) -> None:
        namespace = self.core.namespaces.create("photo")
        definition = self.core.definitions.create(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        older = self._import("older")
        newer = self._import("newer")
        self.core.object_namespaces.assign(older.id, namespace.id)
        self.core.object_namespaces.assign(newer.id, namespace.id)
        self.core.object_attributes.set(older.id, definition.id, 2025)
        self.core.object_attributes.set(newer.id, definition.id, 2026)

        results = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="year",
                        operator=ComparisonOperator.GREATER,
                        namespace="photo",
                        value=2025,
                    ),
                )
            )
        )

        self.assertEqual([item.id for item in results], [newer.id])

    def test_null_comparisons(self) -> None:
        namespace = self.core.namespaces.create("photo")
        definition = self.core.definitions.create(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        with_value = self._import("with")
        without_value = self._import("without")
        self.core.object_namespaces.assign(with_value.id, namespace.id)
        self.core.object_namespaces.assign(without_value.id, namespace.id)
        self.core.object_attributes.set(with_value.id, definition.id, 2026)

        is_null = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="year",
                        namespace="photo",
                        value=None,
                    ),
                )
            )
        )
        not_null = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="year",
                        operator=ComparisonOperator.NOT_EQUAL,
                        namespace="photo",
                        value=None,
                    ),
                )
            )
        )

        self.assertEqual([item.id for item in is_null], [without_value.id])
        self.assertEqual([item.id for item in not_null], [with_value.id])

    def test_not_equal_includes_null_values(self) -> None:
        namespace = self.core.namespaces.create("photo")
        definition = self.core.definitions.create(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        null_obj = self._import("null")
        other_obj = self._import("other")
        self.core.object_namespaces.assign(null_obj.id, namespace.id)
        self.core.object_namespaces.assign(other_obj.id, namespace.id)
        self.core.object_attributes.set(other_obj.id, definition.id, 2024)

        results = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="year",
                        operator=ComparisonOperator.NOT_EQUAL,
                        namespace="photo",
                        value=2025,
                    ),
                )
            )
        )

        self.assertEqual({item.id for item in results}, {null_obj.id, other_obj.id})

    def test_list_filter_matches_any_element(self) -> None:
        definition = self.core.definitions.create(
            "keywords",
            AttributeType.LIST,
            element_type=AttributeType.TEXT,
        )
        match = self._import("match")
        other = self._import("other")
        self.core.object_attributes.set(match.id, definition.id, ["Draft", "Review"])
        self.core.object_attributes.set(other.id, definition.id, ["Archived"])

        results = self.core.search.search(
            SearchCriteria(
                attributes=(
                    AttributeCriterion(
                        key="keywords",
                        value="review",
                    ),
                )
            )
        )

        self.assertEqual([item.id for item in results], [match.id])

    def test_missing_namespace_is_an_error(self) -> None:
        with self.assertRaises(NotFoundError):
            self.core.search.search(
                SearchCriteria(
                    attributes=(
                        AttributeCriterion(
                            key="year",
                            namespace="missing",
                            value=2026,
                        ),
                    )
                )
            )

    def test_missing_free_attribute_returns_no_results(self) -> None:
        self._import("doc")

        results = self.core.search.search(
            SearchCriteria(attributes=(AttributeCriterion(key="missing", value="x"),))
        )

        self.assertEqual(results, [])

    def test_ordering_on_text_is_an_error(self) -> None:
        self.core.definitions.create("color", AttributeType.TEXT)

        with self.assertRaises(ValidationError):
            self.core.search.search(
                SearchCriteria(
                    attributes=(
                        AttributeCriterion(
                            key="color",
                            operator=ComparisonOperator.GREATER,
                            value="red",
                        ),
                    )
                )
            )


class PreviewTests(CoreTestCase):
    def test_branch_move_preview_lists_affected_objects(self) -> None:
        work = self.core.tags.create("Work")
        interests = self.core.tags.create("Interests")
        ferrari = self.core.tags.create("Ferrari")
        roots = {node.tag.id: node.branch for node in self.core.tree.build()}
        ferrari_branch = self.core.branches.create(ferrari.id, roots[work.id].id)
        obj = self._import("doc", ferrari_branch.id)

        preview = self.core.preview.preview_branch_move(
            ferrari_branch.id, roots[interests.id].id
        )

        self.assertFalse(preview.has_conflicts)
        self.assertIn(obj.id, preview.affected_objects)

    def test_namespace_delete_preview_counts_definitions_and_objects(self) -> None:
        namespace = self.core.namespaces.create("photo")
        definition = self.core.definitions.create(
            "year", AttributeType.NUMBER, namespace_id=namespace.id
        )
        obj = self._import("doc")
        self.core.object_namespaces.assign(obj.id, namespace.id)
        self.core.object_attributes.set(obj.id, definition.id, 2026)

        preview = self.core.preview.preview_namespace_delete(namespace.id)

        self.assertIn(obj.id, preview.affected_objects)
        self.assertIn(definition.id, preview.affected_definitions)

    def test_object_remove_preview_lists_definitions(self) -> None:
        definition = self.core.definitions.create("color", AttributeType.TEXT)
        obj = self._import("doc")
        self.core.object_attributes.set(obj.id, definition.id, "red")

        preview = self.core.preview.preview_object_remove(obj.id)

        self.assertFalse(preview.has_conflicts)
        self.assertEqual(preview.affected_objects, (obj.id,))
        self.assertEqual(preview.affected_definitions, (definition.id,))

    def test_preview_does_not_modify_data(self) -> None:
        work = self.core.tags.create("Work")
        root = next(
            node for node in self.core.tree.build() if node.tag.id == work.id
        ).branch

        preview = self.core.preview.preview_tag_delete(work.id)

        self.assertFalse(preview.has_conflicts)
        self.assertIsNotNone(self.core.tree.build())
        self.assertIn(
            root.id,
            {branch.id for branch in self._all_branches(work.id)},
        )

    def _all_branches(self, tag_id):
        return [node.branch for node in self.core.tree.build() if node.tag.id == tag_id]


class RepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.database = DuckDBDatabase()
        self.addCleanup(self.database.close)
        self.connection = self.database.connection

    def test_memory_database_reports_its_path(self) -> None:
        self.assertEqual(self.database.path, Path(":memory:"))

    def test_open_without_path_uses_the_default_location(self) -> None:
        from unittest.mock import patch

        target = Path(tempfile.gettempdir()) / "elevia-default-test.duckdb"
        self.addCleanup(lambda: target.unlink(missing_ok=True))

        with patch("elevia_core.core.default_database_path", return_value=target):
            core = EleviaCore.open()
        self.addCleanup(core.close)

        self.assertEqual(core.database_path, target)
        self.assertTrue(target.exists())

    def test_state_survives_reopening(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "elevia.duckdb"

            first = EleviaCore.open(path)
            tag = first.tags.create("Work")
            first.close()

            second = EleviaCore.open(path)
            self.addCleanup(second.close)
            roots = {node.tag.id: node for node in second.tree.build()}
            self.assertIn(tag.id, roots)
            self.assertTrue(roots[tag.id].branch.is_root)

    def test_os_file_object_roundtrip(self) -> None:
        repository = DuckDBObjectRepository(self.connection)
        obj = OSFileObject(name="Photo", path="/tmp/photo.jpg")

        repository.add(obj)

        loaded = repository.get(obj.id)
        self.assertIsInstance(loaded, OSFileObject)
        self.assertEqual(loaded.path, Path("/tmp/photo.jpg"))
        self.assertTrue(loaded.is_available)

        loaded.mark_unavailable()
        repository.save(loaded)
        reloaded = repository.get(obj.id)
        self.assertFalse(reloaded.is_available)

    def test_decimal_attribute_roundtrip(self) -> None:
        from elevia_core.domain.attributes import AttributeDefinition

        definition = AttributeDefinition("amount", AttributeType.NUMBER)
        repository = DuckDBObjectAttributeRepository(self.connection)
        obj = OSFileObject(name="Invoice", path="/tmp/invoice.pdf")
        DuckDBObjectRepository(self.connection).add(obj)
        from elevia_core.domain.attributes import ObjectAttribute

        repository.set(ObjectAttribute.create(obj.id, definition, Decimal("10.25")))

        loaded = repository.get(obj.id, definition.id)
        self.assertEqual(loaded.value, Decimal("10.25"))

    def test_encode_value_preserves_nested_decimals(self) -> None:
        self.assertEqual(
            encode_value(Decimal("1.5")),
            '{"$decimal": "1.5"}',
        )

    def test_transaction_rolls_back(self) -> None:
        tags = DuckDBTagRepository(self.connection)
        transactions = DuckDBTransactionManager(self.connection)
        tag = Tag("Work")

        with self.assertRaises(RuntimeError), transactions.begin():
            tags.add(tag)
            raise RuntimeError("fail")

        self.assertIsNone(tags.get(tag.id))

    def test_tagging_is_persisted(self) -> None:
        from elevia_core.infrastructure.duckdb.repositories import (
            DuckDBTaggingRepository,
        )

        tags = DuckDBTagRepository(self.connection)
        tag = Tag("Work")
        tags.add(tag)
        branch = self.connection.execute("SELECT id FROM branches LIMIT 1").fetchone()[
            0
        ]
        table = DuckDBTaggingRepository(self.connection)
        from uuid import uuid4

        tagging = Tagging(object_id=uuid4(), branch_id=branch)
        table.add(tagging)
        self.assertIsNotNone(table.get(tagging.object_id, branch))


if __name__ == "__main__":
    unittest.main()
