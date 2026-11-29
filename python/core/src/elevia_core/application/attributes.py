"""Application services for namespaces, definitions, and object values."""

from __future__ import annotations

from uuid import UUID

from elevia_core.application.ports.repositories import (
    AttributeDefinitionRepository,
    NamespaceRepository,
    ObjectAttributeRepository,
    ObjectNamespaceRepository,
    ObjectRepository,
)
from elevia_core.application.ports.transactions import TransactionManager
from elevia_core.domain.attributes import (
    AttributeDefinition,
    AttributeNamespace,
    AttributeType,
    AttributeValue,
    ObjectAttribute,
    ObjectNamespace,
    PrimitiveValue,
)
from elevia_core.errors import ConflictError, NotFoundError, ValidationError


class AttributeNamespaceService:
    """Create, rename, and delete namespaces (R33–R36)."""

    def __init__(
        self,
        namespaces: NamespaceRepository,
        definitions: AttributeDefinitionRepository,
        object_namespaces: ObjectNamespaceRepository,
        object_attributes: ObjectAttributeRepository,
        transactions: TransactionManager,
    ) -> None:
        self._namespaces = namespaces
        self._definitions = definitions
        self._object_namespaces = object_namespaces
        self._object_attributes = object_attributes
        self._transactions = transactions

    def create(self, name: str) -> AttributeNamespace:
        """Create an empty namespace template (R34)."""
        namespace = AttributeNamespace(name=name)
        existing = self._namespaces.get_by_name(namespace.name)
        if existing is not None:
            raise ConflictError(f"A namespace named {namespace.name!r} already exists.")

        with self._transactions.begin():
            self._namespaces.add(namespace)

        return namespace

    def rename(self, namespace_id: UUID, name: str) -> AttributeNamespace:
        """Rename a namespace without changing its identity (R36)."""
        namespace = self._require_namespace(namespace_id)
        existing = self._namespaces.get_by_name(name)
        if existing is not None and existing.id != namespace.id:
            raise ConflictError(f"A namespace named {name!r} already exists.")

        namespace.rename(name)

        with self._transactions.begin():
            self._namespaces.save(namespace)

        return namespace

    def delete(self, namespace_id: UUID) -> None:
        """Delete a namespace, its definitions, assignments, and values (R35)."""
        self._require_namespace(namespace_id)

        with self._transactions.begin():
            for definition in self._definitions.list_for_namespace(namespace_id):
                self._object_attributes.delete_for_definition(definition.id)
                self._definitions.delete(definition.id)
            self._object_namespaces.delete_for_namespace(namespace_id)
            self._namespaces.delete(namespace_id)

    def _require_namespace(self, namespace_id: UUID) -> AttributeNamespace:
        namespace = self._namespaces.get(namespace_id)
        if namespace is None:
            raise NotFoundError(f"Attribute namespace {namespace_id} does not exist.")
        return namespace


class ObjectNamespaceService:
    """Assign namespaces to objects as a whole (R34, R43)."""

    def __init__(
        self,
        objects: ObjectRepository,
        namespaces: NamespaceRepository,
        object_namespaces: ObjectNamespaceRepository,
        transactions: TransactionManager,
    ) -> None:
        self._objects = objects
        self._namespaces = namespaces
        self._object_namespaces = object_namespaces
        self._transactions = transactions

    def assign(self, object_id: UUID, namespace_id: UUID) -> ObjectNamespace:
        """Assign a namespace to an object, idempotently.

        Raises:
            NotFoundError: If the object or namespace does not exist.
        """
        if self._objects.get(object_id) is None:
            raise NotFoundError(f"Object {object_id} does not exist.")
        if self._namespaces.get(namespace_id) is None:
            raise NotFoundError(f"Attribute namespace {namespace_id} does not exist.")

        assignment = ObjectNamespace(
            object_id=object_id,
            namespace_id=namespace_id,
        )
        if self._object_namespaces.exists(object_id, namespace_id):
            return assignment

        with self._transactions.begin():
            self._object_namespaces.add(assignment)

        return assignment


class AttributeDefinitionService:
    """Create and delete attribute definitions (R37–R41)."""

    def __init__(
        self,
        definitions: AttributeDefinitionRepository,
        namespaces: NamespaceRepository,
        object_attributes: ObjectAttributeRepository,
        transactions: TransactionManager,
    ) -> None:
        self._definitions = definitions
        self._namespaces = namespaces
        self._object_attributes = object_attributes
        self._transactions = transactions

    def create(
        self,
        key: str,
        value_type: AttributeType,
        *,
        namespace_id: UUID | None = None,
        element_type: AttributeType | None = None,
        enum_value_type: AttributeType | None = None,
        allowed_values: tuple[PrimitiveValue, ...] = (),
    ) -> AttributeDefinition:
        """Create a validated attribute definition.

        Raises:
            NotFoundError: If the namespace does not exist.
            ConflictError: If the key already exists in the same namespace or
                among free definitions.
        """
        if namespace_id is not None and self._namespaces.get(namespace_id) is None:
            raise NotFoundError(f"Attribute namespace {namespace_id} does not exist.")

        definition = AttributeDefinition(
            key=key,
            value_type=value_type,
            namespace_id=namespace_id,
            element_type=element_type,
            enum_value_type=enum_value_type,
            allowed_values=allowed_values,
        )
        existing = self._definitions.find(namespace_id, definition.key)
        if existing is not None:
            raise ConflictError(
                f"Attribute {definition.key!r} is already defined in this context."
            )

        with self._transactions.begin():
            self._definitions.add(definition)

        return definition

    def delete(self, definition_id: UUID) -> None:
        """Delete a definition and its values on objects (R40)."""
        self._require_definition(definition_id)

        with self._transactions.begin():
            self._object_attributes.delete_for_definition(definition_id)
            self._definitions.delete(definition_id)

    def _require_definition(self, definition_id: UUID) -> AttributeDefinition:
        definition = self._definitions.get(definition_id)
        if definition is None:
            raise NotFoundError(f"Attribute definition {definition_id} does not exist.")
        return definition


class ObjectAttributeService:
    """Set and unset attribute values on objects (R42–R49)."""

    def __init__(
        self,
        objects: ObjectRepository,
        definitions: AttributeDefinitionRepository,
        object_namespaces: ObjectNamespaceRepository,
        object_attributes: ObjectAttributeRepository,
        transactions: TransactionManager,
    ) -> None:
        self._objects = objects
        self._definitions = definitions
        self._object_namespaces = object_namespaces
        self._object_attributes = object_attributes
        self._transactions = transactions

    def set(
        self,
        object_id: UUID,
        definition_id: UUID,
        value: AttributeValue | None,
    ) -> ObjectAttribute:
        """Assign a validated value to an object.

        When the definition belongs to a namespace, the object must already
        have that namespace assigned (R43).

        Raises:
            NotFoundError: If the object or definition does not exist.
            ValidationError: If the namespace is not assigned to the object.
            AttributeValueError: If the value does not match the definition.
        """
        if self._objects.get(object_id) is None:
            raise NotFoundError(f"Object {object_id} does not exist.")
        definition = self._definitions.get(definition_id)
        if definition is None:
            raise NotFoundError(f"Attribute definition {definition_id} does not exist.")
        if definition.namespace_id is not None and not self._object_namespaces.exists(
            object_id, definition.namespace_id
        ):
            raise ValidationError(
                "The attribute namespace must be assigned to the object first."
            )

        attribute = ObjectAttribute.create(object_id, definition, value)

        with self._transactions.begin():
            self._object_attributes.set(attribute)

        return attribute

    def unset(self, object_id: UUID, definition_id: UUID) -> None:
        """Restore an attribute value to ``NULL`` (R46).

        Raises:
            NotFoundError: If the object or definition does not exist.
        """
        if self._objects.get(object_id) is None:
            raise NotFoundError(f"Object {object_id} does not exist.")
        if self._definitions.get(definition_id) is None:
            raise NotFoundError(f"Attribute definition {definition_id} does not exist.")

        with self._transactions.begin():
            self._object_attributes.remove(object_id, definition_id)


__all__ = [
    "AttributeDefinitionService",
    "AttributeNamespaceService",
    "ObjectAttributeService",
    "ObjectNamespaceService",
]
