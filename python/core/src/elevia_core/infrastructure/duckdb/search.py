"""DuckDB search adapter.

The adapter loads the metadata needed to interpret attribute types, evaluates
the structured criteria, and returns matching objects. Evaluation happens in
Python so NULL, list, enum, and case-insensitive rules stay identical across
storage engines.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID

import duckdb

from elevia_core.application.ports.search import (
    AttributeCriterion,
    ComparisonOperator,
    SearchCriteria,
    TagCriterion,
)
from elevia_core.domain.attributes import AttributeDefinition, AttributeType
from elevia_core.domain.objects import Object
from elevia_core.domain.tags import Branch
from elevia_core.errors import NotFoundError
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

_ORDERING_OPERATORS = frozenset(
    {
        ComparisonOperator.GREATER,
        ComparisonOperator.LESS,
        ComparisonOperator.GREATER_OR_EQUAL,
        ComparisonOperator.LESS_OR_EQUAL,
    }
)


class DuckDBSearchAdapter:
    """Execute structured criteria over a DuckDB connection."""

    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self._objects = DuckDBObjectRepository(connection)
        self._tags = DuckDBTagRepository(connection)
        self._branches = DuckDBBranchRepository(connection)
        self._taggings = DuckDBTaggingRepository(connection)
        self._namespaces = DuckDBNamespaceRepository(connection)
        self._definitions = DuckDBAttributeDefinitionRepository(connection)
        self._object_namespaces = DuckDBObjectNamespaceRepository(connection)
        self._object_attributes = DuckDBObjectAttributeRepository(connection)

    def search(self, criteria: SearchCriteria) -> Sequence[Object]:
        """Return objects satisfying every criterion (R52)."""
        objects = list(self._objects.list_all())
        matched = {obj.id for obj in objects}

        if criteria.tag is not None:
            matched &= self._tag_matches(criteria.tag)

        for attribute in criteria.attributes:
            matched &= self._attribute_matches(attribute)
            if not matched:
                break

        results = [obj for obj in objects if obj.id in matched]
        results.sort(key=lambda obj: (obj.name.casefold(), str(obj.id)))
        return results

    def _tag_matches(self, criterion: TagCriterion) -> set[UUID]:
        if criterion.path == ("*",):
            return {obj.id for obj in self._objects.list_all()}

        branches = list(self._branches.list_all())
        tag_names = {
            tag_id: tag.name.casefold()
            for tag_id in {branch.tag_id for branch in branches}
            if (tag := self._tags.get(tag_id)) is not None
        }
        by_id = {branch.id: branch for branch in branches}
        children: dict[UUID, list[UUID]] = {}
        for branch in branches:
            if branch.parent_id is not None:
                children.setdefault(branch.parent_id, []).append(branch.id)

        expected = tuple(component.casefold() for component in criterion.path)
        starting = {
            branch.id
            for branch in branches
            if self._path_matches(branch, expected, by_id, tag_names)
        }

        matched: set[UUID] = set()
        pending = list(starting)
        while pending:
            branch_id = pending.pop()
            if branch_id in matched:
                continue
            matched.add(branch_id)
            pending.extend(children.get(branch_id, ()))

        object_ids: set[UUID] = set()
        for branch_id in matched:
            object_ids.update(
                tagging.object_id
                for tagging in self._taggings.list_for_branch(branch_id)
            )
        return object_ids

    def _path_matches(
        self,
        branch: Branch,
        expected: tuple[str, ...],
        by_id: dict[UUID, Branch],
        tag_names: dict[UUID, str],
    ) -> bool:
        if tag_names.get(branch.tag_id) != expected[-1]:
            return False

        current = branch
        for component in reversed(expected[:-1]):
            if current.parent_id is None:
                return False
            parent = by_id.get(current.parent_id)
            if parent is None or tag_names.get(parent.tag_id) != component:
                return False
            current = parent

        return True

    def _attribute_matches(self, criterion: AttributeCriterion) -> set[UUID]:
        namespace_id = None
        if criterion.namespace is not None:
            namespace = self._namespaces.get_by_name(criterion.namespace)
            if namespace is None:
                raise NotFoundError(
                    f"Attribute namespace {criterion.namespace!r} does not exist."
                )
            namespace_id = namespace.id

        definition = self._definitions.find(namespace_id, criterion.key)
        if definition is None:
            return set()

        applicable = self._applicable_objects(definition)
        values = {
            attribute.object_id: attribute.value
            for attribute in self._object_attributes.list_for_definition(definition.id)
        }

        matched: set[UUID] = set()
        for object_id in applicable:
            actual = values.get(object_id)
            if self._value_matches(actual, criterion, definition):
                matched.add(object_id)
        return matched

    def _applicable_objects(self, definition: AttributeDefinition) -> set[UUID]:
        if definition.namespace_id is None:
            return {obj.id for obj in self._objects.list_all()}

        return {
            assignment.object_id
            for assignment in self._object_namespaces.list_for_namespace(
                definition.namespace_id
            )
        }

    def _value_matches(
        self,
        actual: object,
        criterion: AttributeCriterion,
        definition: AttributeDefinition,
    ) -> bool:
        expected = criterion.value
        operator = criterion.operator

        if expected is None:
            if operator is ComparisonOperator.EQUAL:
                return actual is None
            if operator is ComparisonOperator.NOT_EQUAL:
                return actual is not None
            return False

        if operator is ComparisonOperator.EQUAL:
            return self._query_equal(actual, expected, definition)
        if operator is ComparisonOperator.NOT_EQUAL:
            if actual is None:
                return True
            return not self._query_equal(actual, expected, definition)

        if actual is None or operator not in _ORDERING_OPERATORS:
            return False
        return self._query_ordering(actual, expected, definition, operator)

    def _query_equal(
        self,
        actual: object,
        expected: object,
        definition: AttributeDefinition,
    ) -> bool:
        if definition.value_type is AttributeType.LIST:
            if actual is None or not isinstance(actual, tuple):
                return False
            if definition.element_type is None:
                return False
            return any(
                self._scalar_equal(element, expected, definition.element_type)
                for element in actual
            )

        value_type = definition.value_type
        if value_type is AttributeType.ENUM:
            if definition.enum_value_type is None:
                return False
            value_type = definition.enum_value_type
        return self._scalar_equal(actual, expected, value_type)

    def _scalar_equal(
        self,
        left: object,
        right: object,
        value_type: AttributeType,
    ) -> bool:
        if value_type is AttributeType.TEXT:
            return str(left).casefold() == str(right).casefold()
        if value_type is AttributeType.NUMBER:
            return self._decimal(left) == self._decimal(right)
        return left == right

    def _query_ordering(
        self,
        actual: object,
        expected: object,
        definition: AttributeDefinition,
        operator: ComparisonOperator,
    ) -> bool:
        if definition.value_type is AttributeType.NUMBER:
            left = self._decimal(actual)
            right = self._decimal(expected)
        elif definition.value_type is AttributeType.DATE:
            left = date.fromisoformat(str(actual))
            right = date.fromisoformat(str(expected))
        else:
            return False

        if operator is ComparisonOperator.GREATER:
            return left > right
        if operator is ComparisonOperator.LESS:
            return left < right
        if operator is ComparisonOperator.GREATER_OR_EQUAL:
            return left >= right
        return left <= right

    @staticmethod
    def _decimal(value: object) -> Decimal:
        return Decimal(str(value))


__all__ = ["DuckDBSearchAdapter"]
