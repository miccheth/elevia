"""Validation and coordination for read-only searches (R50–R60)."""

from __future__ import annotations

from collections.abc import Sequence

from elevia_core.application.ports.repositories import (
    AttributeDefinitionRepository,
    NamespaceRepository,
)
from elevia_core.application.ports.search import (
    AttributeCriterion,
    ComparisonOperator,
    SearchAdapter,
    SearchCriteria,
)
from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeType,
)
from elevia_core.domain.objects import Object
from elevia_core.errors import NotFoundError, ValidationError

_ORDERING_OPERATORS = frozenset(
    {
        ComparisonOperator.GREATER,
        ComparisonOperator.LESS,
        ComparisonOperator.GREATER_OR_EQUAL,
        ComparisonOperator.LESS_OR_EQUAL,
    }
)


class SearchService:
    """Validate criteria and coordinate a read-only search (R50, R51)."""

    def __init__(
        self,
        search: SearchAdapter,
        namespaces: NamespaceRepository,
        definitions: AttributeDefinitionRepository,
    ) -> None:
        self._search = search
        self._namespaces = namespaces
        self._definitions = definitions

    def search(self, criteria: SearchCriteria) -> Sequence[Object]:
        """Validate the criteria and return matching objects.

        Raises:
            NotFoundError: If an attribute refers to a nonexistent namespace.
            ValidationError: If an operator or value is invalid for the
                attribute's type.
        """
        for attribute in criteria.attributes:
            self._validate_attribute_criterion(attribute)

        return self._search.search(criteria)

    def _validate_attribute_criterion(
        self,
        criterion: AttributeCriterion,
    ) -> None:
        definition = self._resolve_definition(criterion)
        if definition is None:
            # A condition on a nonexistent free attribute returns no results.
            return

        if criterion.value is None:
            if criterion.operator not in (
                ComparisonOperator.EQUAL,
                ComparisonOperator.NOT_EQUAL,
            ):
                raise ValidationError(
                    "Ordering operators cannot be used with a NULL value."
                )
            return

        if criterion.operator in _ORDERING_OPERATORS and definition.value_type not in (
            AttributeType.NUMBER,
            AttributeType.DATE,
        ):
            raise ValidationError(
                "Ordering operators are allowed only for NUMBER or DATE attributes."
            )

        definition.validate_lookup_value(criterion.value)

    def _resolve_definition(
        self,
        criterion: AttributeCriterion,
    ) -> AttributeDefinition | None:
        namespace_id = None
        if criterion.namespace is not None:
            namespace = self._namespaces.get_by_name(criterion.namespace)
            if namespace is None:
                raise NotFoundError(
                    f"Attribute namespace {criterion.namespace!r} does not exist."
                )
            namespace_id = namespace.id

        return self._definitions.find(namespace_id, criterion.key)


__all__ = ["SearchService"]
