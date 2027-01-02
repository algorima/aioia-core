"""
CRUD repository protocol and type definitions for AIoIA projects.

Defines the interface for generic CRUD operations and filter types.
"""

from __future__ import annotations

from typing import (
    Any,
    Generic,
    Literal,
    NotRequired,
    Protocol,
    TypedDict,
    TypeGuard,
    TypeVar,
)

from pydantic import BaseModel
from sqlalchemy.orm import Session

# Filter type definitions (compatible with Refine's filter structure)
FilterOperator = Literal[
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
    "in",
    "contains",
    "startswith",
    "endswith",
    "null",
    "nnull",
]

ConditionalOperator = Literal["or", "and"]


class LogicalFilter(TypedDict):
    """
    Single field filter condition.

    Example:
        {"field": "status", "operator": "eq", "value": "active"}
        {"field": "status", "operator": "null"}  # value not required for null/nnull
    """

    field: str
    operator: FilterOperator
    value: NotRequired[Any]


class ConditionalFilter(TypedDict):
    """
    OR/AND combination filter.

    Example:
        {"operator": "or", "value": [
            {"field": "status", "operator": "eq", "value": "active"},
            {"field": "status", "operator": "eq", "value": "pending"}
        ]}
    """

    operator: ConditionalOperator
    value: list[CrudFilter]


CrudFilter = LogicalFilter | ConditionalFilter


def is_logical_filter(f: CrudFilter) -> TypeGuard[LogicalFilter]:
    """Type guard to narrow CrudFilter to LogicalFilter."""
    return "field" in f


def is_conditional_filter(f: CrudFilter) -> TypeGuard[ConditionalFilter]:
    """Type guard to narrow CrudFilter to ConditionalFilter."""
    return "field" not in f and "operator" in f


ModelType = TypeVar("ModelType", bound=BaseModel)
CreateSchemaType_contra = TypeVar(
    "CreateSchemaType_contra", bound=BaseModel, contravariant=True
)
UpdateSchemaType_contra = TypeVar(
    "UpdateSchemaType_contra", bound=BaseModel, contravariant=True
)


class CrudRepositoryProtocol(  # pylint: disable=unnecessary-ellipsis,redundant-returns-doc
    Protocol, Generic[ModelType, CreateSchemaType_contra, UpdateSchemaType_contra]
):
    """
    Protocol defining the basic CRUD operations interface.

    This protocol defines the interface for basic CRUD (Create, Read, Update, Delete)
    operations. All CRUD repositories must implement this protocol.

    Note: Protocol methods use ellipsis (...) as body, which is required by type checkers
    (pyright) to validate return types. Pylint's unnecessary-ellipsis warning is disabled
    for this valid use case.
    """

    def get_by_id(self, item_id: str) -> ModelType | None:
        """
        Retrieve an item by its ID.

        Args:
            item_id: Unique identifier of the item to retrieve

        Returns:
            The found item or None if not found
        """
        ...

    def get_all(
        self,
        current: int = 1,
        page_size: int = 10,
        sort: list[tuple[str, str]] | None = None,
        filters: list[CrudFilter] | None = None,
    ) -> tuple[list[ModelType], int]:
        """
        Retrieve all items with pagination, sorting, and filtering.

        Args:
            current: Current page number (1-indexed)
            page_size: Number of items per page
            sort: Sort criteria as [(field, order), ...] where order is 'asc' or 'desc'
                Example: [('created_at', 'desc'), ('name', 'asc')]
            filters: Filter conditions as list of CrudFilter (LogicalFilter or ConditionalFilter)
                Supported operators: eq, ne, contains, gt, gte, lt, lte, in, null, nnull, or, and
                Example: [{'field': 'status', 'operator': 'eq', 'value': 'active'}]

        Returns:
            Tuple of (list of items, total count)
        """
        ...

    def create(self, schema: CreateSchemaType_contra) -> ModelType:
        """
        Create a new item.

        Args:
            schema: Data for the new item

        Returns:
            The created item
        """
        ...

    def update(self, item_id: str, schema: UpdateSchemaType_contra) -> ModelType | None:
        """
        Update an existing item.

        Args:
            item_id: Unique identifier of the item to update
            schema: Data to update

        Returns:
            The updated item or None if not found
        """
        ...

    def delete(self, item_id: str) -> bool:
        """
        Delete an item.

        In case of exceptions such as database constraint violations,
        the exception should be propagated as-is.

        Args:
            item_id: Unique identifier of the item to delete

        Returns:
            True if deletion succeeded, False if item not found
        """
        ...


class DatabaseRepositoryProtocol(
    CrudRepositoryProtocol[ModelType, CreateSchemaType_contra, UpdateSchemaType_contra],
    Protocol,
):
    """
    Protocol for database repositories using SQLAlchemy sessions.

    This protocol extends CrudRepositoryProtocol to define the interface for repositories
    that use database sessions.
    """

    def __init__(self, db_session: Session) -> None:
        """
        Initialize database repository.

        Args:
            db_session: SQLAlchemy database session
        """


RepositoryType = TypeVar("RepositoryType", bound=CrudRepositoryProtocol)

OwnerIdType_contra = TypeVar("OwnerIdType_contra", bound=str, contravariant=True)


class OwnedCrudRepositoryProtocol(  # pylint: disable=unnecessary-ellipsis
    Protocol,
    Generic[
        ModelType, CreateSchemaType_contra, UpdateSchemaType_contra, OwnerIdType_contra
    ],
):
    """
    CRUD over items that each belong to one owner.

    Every method takes the owner as a required keyword argument and reaches only
    that owner's items, so a caller cannot read or change an item without saying
    whose it is. Another owner's item is answered exactly like a missing one.

    Keep this contract apart from ``CrudRepositoryProtocol``: a contract that
    inherits both would again offer methods that take ``item_id`` alone. Give the
    owner its own type (``NewType("PrincipalId", str)``) and create it only where
    the request is authenticated; type checkers then reject a raw string.
    """

    def get_by_id(
        self, item_id: str, *, owner_id: OwnerIdType_contra
    ) -> ModelType | None:
        """Return the owner's item, or None when it is missing or someone else's."""
        ...

    def get_all(
        self,
        *,
        owner_id: OwnerIdType_contra,
        current: int = 1,
        page_size: int = 10,
        sort: list[tuple[str, str]] | None = None,
        filters: list[CrudFilter] | None = None,
    ) -> tuple[list[ModelType], int]:
        """Return one page of the owner's items and their total count."""
        ...

    def create(
        self, schema: CreateSchemaType_contra, *, owner_id: OwnerIdType_contra
    ) -> ModelType:
        """Create an item that belongs to the owner."""
        ...

    def update(
        self,
        item_id: str,
        schema: UpdateSchemaType_contra,
        *,
        owner_id: OwnerIdType_contra,
    ) -> ModelType | None:
        """Update the owner's item, or return None when it is missing or someone else's."""
        ...

    def delete(self, item_id: str, *, owner_id: OwnerIdType_contra) -> bool:
        """Delete the owner's item. False when it is missing or someone else's."""
        ...


OwnedRepositoryType = TypeVar("OwnedRepositoryType", bound=OwnedCrudRepositoryProtocol)


class OwnedDatabaseRepositoryProtocol(
    OwnedCrudRepositoryProtocol[
        ModelType, CreateSchemaType_contra, UpdateSchemaType_contra, OwnerIdType_contra
    ],
    Protocol,
):
    """An ``OwnedCrudRepositoryProtocol`` that is built from one SQLAlchemy session."""

    def __init__(self, db_session: Session) -> None:
        """
        Initialize database repository.

        Args:
            db_session: SQLAlchemy database session
        """


class UnitOfWork(Protocol):
    """
    Transaction boundary owned by the caller (e.g. a use case), not by repositories.

    Repositories created with ``autocommit=False`` only flush their writes; the caller
    ends the transaction with ``commit()`` or ``rollback()``. A SQLAlchemy ``Session``
    satisfies this protocol as is.
    """

    def commit(self) -> None:
        """Commit every write made since the transaction began."""

    def rollback(self) -> None:
        """Discard every write made since the transaction began."""


# Deprecated aliases for backwards compatibility
CrudManagerProtocol = CrudRepositoryProtocol
DatabaseManagerProtocol = DatabaseRepositoryProtocol

# TypeVar aliases need to be redefined (cannot alias TypeVar directly)
ManagerType = TypeVar("ManagerType", bound=CrudRepositoryProtocol)
