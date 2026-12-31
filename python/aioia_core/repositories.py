"""
Generic CRUD repository pattern for AIoIA projects.

Provides BaseRepository for database operations with pagination, filtering, and sorting.
"""

from __future__ import annotations

from abc import ABC
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar, cast
from uuid import uuid4

from pydantic import BaseModel as PydanticBaseModel
from sqlalchemy import ColumnElement, and_, desc, or_
from sqlalchemy.orm import Session

from aioia_core.models import BaseModel
from aioia_core.types import CrudFilter, is_conditional_filter, is_logical_filter

ModelType = TypeVar("ModelType", bound=PydanticBaseModel)
DBModelType = TypeVar("DBModelType", bound=BaseModel)
CreateSchemaType = TypeVar("CreateSchemaType", bound=PydanticBaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=PydanticBaseModel)
OwnerIdType = TypeVar("OwnerIdType", bound=str)

# Conditions a public method adds to every query it runs, on top of the item ID
# and the caller's filters. Empty for BaseRepository; the owner for BaseOwnedRepository.
Scope = list[ColumnElement[bool]]


class BaseSessionRepository:  # pylint: disable=too-few-public-methods
    """
    Base for repositories that write through one SQLAlchemy session.

    Every write method ends with ``_commit_or_flush()``. With ``autocommit=True``
    (the default) each write commits on its own. With ``autocommit=False`` writes
    are only flushed and the caller ends the transaction through a
    ``aioia_core.types.UnitOfWork`` (for example the same session).

    Args:
        db_session: SQLAlchemy session.
        autocommit: Whether write methods commit. Pass False when the caller owns
            the transaction.
    """

    def __init__(self, db_session: Session, *, autocommit: bool = True):
        self.db_session = db_session
        self.autocommit = autocommit

    def _commit_or_flush(self) -> None:
        """Commit when this repository owns the transaction; flush otherwise."""
        if self.autocommit:
            self.db_session.commit()
        else:
            self.db_session.flush()


class _ScopedCrudRepository(
    BaseSessionRepository,
    ABC,
    Generic[ModelType, DBModelType, CreateSchemaType, UpdateSchemaType],
):
    """
    The CRUD queries shared by ``BaseRepository`` and ``BaseOwnedRepository``.

    Each query takes a ``Scope``. The public classes differ only in the scope they
    pass and in the method signatures they expose.

    Args:
        db_session: SQLAlchemy session.
        db_model: SQLAlchemy model class.
        convert_to_model: Function to convert DB model to Pydantic model.
        convert_to_db_model: Function to convert Pydantic model to DB model data dict.
        default_load_options: Default SQLAlchemy loader options to apply to queries.
        autocommit: Whether ``create``/``update``/``delete`` commit. Pass False when
            the caller owns the transaction (see ``BaseSessionRepository``).
    """

    def __init__(
        self,
        db_session: Session,
        db_model: type[DBModelType],
        convert_to_model: Callable[[DBModelType], ModelType],
        convert_to_db_model: Callable[[CreateSchemaType], dict],
        default_load_options: list[Any] | None = None,
        *,
        autocommit: bool = True,
    ):
        super().__init__(db_session, autocommit=autocommit)
        self.db_model = db_model
        self.convert_to_model = convert_to_model
        self.convert_to_db_model = convert_to_db_model
        self.default_load_options = (
            default_load_options if default_load_options is not None else []
        )

    def _get(
        self, item_id: str, scope: Scope, load_options: list[Any] | None = None
    ) -> ModelType | None:
        query = self.db_session.query(self.db_model)

        options_to_apply = self.default_load_options
        if load_options is not None:
            options_to_apply = load_options

        if options_to_apply:
            query = query.options(*options_to_apply)

        db_item = query.filter(self.db_model.id == item_id, *scope).first()
        return self.convert_to_model(db_item) if db_item else None

    def _list(
        self,
        scope: Scope,
        current: int,
        page_size: int,
        sort: list[tuple[str, str]] | None,
        filters: list[CrudFilter] | None,
        load_options: list[Any] | None = None,
    ) -> tuple[list[ModelType], int]:
        # Start with base query
        query = self.db_session.query(self.db_model).filter(*scope)

        # Apply loading options
        options_to_apply = self.default_load_options
        if load_options is not None:
            options_to_apply = load_options

        if options_to_apply:
            query = query.options(*options_to_apply)

        # Apply filters
        if filters:
            filter_conditions = self._build_filter_conditions(filters)
            if filter_conditions:
                query = query.filter(and_(*filter_conditions))

        # Apply sorting
        if sort:
            for field, order in sort:
                column = getattr(self.db_model, field, None)
                if column is None:
                    continue
                if order.lower() == "desc":
                    query = query.order_by(desc(column))
                else:
                    query = query.order_by(column)
        elif hasattr(self.db_model, "created_at"):
            query = query.order_by(desc(self.db_model.created_at))

        # Get total count
        total = query.count()

        # Apply pagination
        if page_size >= 0:
            offset = (current - 1) * page_size
            query = query.offset(offset).limit(page_size)

        db_items = query.all()

        return [self.convert_to_model(item) for item in db_items], total

    def _build_filter_conditions(
        self, filters: list[CrudFilter]
    ) -> list[ColumnElement[bool]]:
        """Recursively builds SQLAlchemy filter conditions from filter criteria."""
        conditions: list[ColumnElement[bool]] = []
        for filter_item in filters:
            if is_conditional_filter(filter_item):
                nested_conditions = self._build_filter_conditions(filter_item["value"])
                if nested_conditions:
                    if filter_item["operator"] == "or":
                        conditions.append(or_(*nested_conditions))
                    else:
                        conditions.append(and_(*nested_conditions))
                continue

            if not is_logical_filter(filter_item):
                continue

            field = filter_item["field"]
            operator = filter_item["operator"]

            column = getattr(self.db_model, field, None)
            if column is None:
                continue

            # Handle value-less operators first
            if operator == "null":
                conditions.append(column.is_(None))
                continue
            if operator == "nnull":
                conditions.append(column.isnot(None))
                continue

            value = filter_item.get("value")
            if value is None:  # Skip operators that require a value
                continue

            if operator == "eq":
                conditions.append(column == value)
            elif operator == "ne":
                conditions.append(column != value)
            elif operator == "contains":
                conditions.append(column.ilike(f"%{value}%"))
            elif operator == "startswith":
                conditions.append(column.ilike(f"{value}%"))
            elif operator == "endswith":
                conditions.append(column.ilike(f"%{value}"))
            elif operator == "gt":
                conditions.append(column > value)
            elif operator == "gte":
                conditions.append(column >= value)
            elif operator == "lt":
                conditions.append(column < value)
            elif operator == "lte":
                conditions.append(column <= value)
            elif operator == "in":
                conditions.append(column.in_(value))

        return conditions

    def _insert(self, schema: CreateSchemaType, forced: dict[str, Any]) -> ModelType:
        """Insert the schema's data, with ``forced`` overriding what the schema says."""
        create_data = {**self.convert_to_db_model(schema), **forced}

        if "id" not in create_data or create_data.get("id") is None:
            create_data["id"] = str(uuid4())

        if hasattr(self.db_model, "created_at") and (
            "created_at" not in create_data or create_data.get("created_at") is None
        ):
            create_data["created_at"] = datetime.now(timezone.utc)
        if hasattr(self.db_model, "updated_at") and (
            "updated_at" not in create_data or create_data.get("updated_at") is None
        ):
            create_data["updated_at"] = datetime.now(timezone.utc)

        db_item = self.db_model(**create_data)
        self.db_session.add(db_item)
        self._commit_or_flush()
        self.db_session.refresh(db_item)
        return self.convert_to_model(db_item)

    def _modify(
        self,
        item_id: str,
        schema: UpdateSchemaType,
        scope: Scope,
        protected: frozenset[str] = frozenset(),
    ) -> ModelType | None:
        """Apply the schema's set fields, except ``protected`` ones, to an item in scope."""
        db_item = (
            self.db_session.query(self.db_model)
            .filter(self.db_model.id == item_id, *scope)
            .first()
        )
        if not db_item:
            return None

        update_data = schema.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field not in protected and hasattr(db_item, field):
                setattr(db_item, field, value)

        if hasattr(db_item, "updated_at"):
            db_item.updated_at = datetime.now(timezone.utc)

        self._commit_or_flush()
        self.db_session.refresh(db_item)
        return self.convert_to_model(db_item)

    def _remove(self, item_id: str, scope: Scope) -> bool:
        db_item = (
            self.db_session.query(self.db_model)
            .filter(self.db_model.id == item_id, *scope)
            .first()
        )
        if not db_item:
            return False

        self.db_session.delete(db_item)
        self._commit_or_flush()
        return True


class BaseRepository(
    _ScopedCrudRepository[ModelType, DBModelType, CreateSchemaType, UpdateSchemaType],
    Generic[ModelType, DBModelType, CreateSchemaType, UpdateSchemaType],
):
    """
    Base repository class for basic database CRUD operations.

    Its methods reach any row by ID. For rows that each belong to one user, use
    ``BaseOwnedRepository`` so the owner cannot be left out.

    Args:
        db_session: SQLAlchemy session.
        db_model: SQLAlchemy model class.
        convert_to_model: Function to convert DB model to Pydantic model.
        convert_to_db_model: Function to convert Pydantic model to DB model data dict.
        default_load_options: Default SQLAlchemy loader options to apply to queries.
        autocommit: Whether ``create``/``update``/``delete`` commit. Pass False when
            the caller owns the transaction (see ``BaseSessionRepository``).
    """

    def get_by_id(
        self, item_id: str, load_options: list[Any] | None = None
    ) -> ModelType | None:
        """Retrieves an item by its ID, with optional eager loading."""
        return self._get(item_id, [], load_options)

    def get_all(
        self,
        current: int = 1,
        page_size: int = 10,
        sort: list[tuple[str, str]] | None = None,
        filters: list[CrudFilter] | None = None,
        load_options: list[Any] | None = None,
    ) -> tuple[list[ModelType], int]:
        """
        Retrieves all items with pagination, sorting, filtering, and optional eager loading.

        Args:
            current: Current page number (starts from 1).
            page_size: Number of items per page.
            sort: Sort criteria [(field_name, 'asc'|'desc'), ...].
            filters: Filter criteria [{'field': field_name, 'operator': operator, 'value': value}, ...].
            load_options: SQLAlchemy loader options to apply to the query.

        Returns:
            A tuple containing the list of items and the total number of items.
        """
        return self._list([], current, page_size, sort, filters, load_options)

    def create(self, schema: CreateSchemaType) -> ModelType:
        """Creates a new item."""
        return self._insert(schema, {})

    def update(self, item_id: str, schema: UpdateSchemaType) -> ModelType | None:
        """Updates an existing item."""
        return self._modify(item_id, schema, [])

    def delete(self, item_id: str) -> bool:
        """
        Deletes an item by its ID.
        Any database exceptions (e.g., IntegrityError for foreign key constraints)
        are intentionally not caught here and will be propagated.

        Args:
            item_id: The unique identifier of the item to delete.

        Returns:
            True if the item was found and deleted successfully.
            False if the item was not found.
        """
        return self._remove(item_id, [])


class BaseOwnedRepository(
    _ScopedCrudRepository[ModelType, DBModelType, CreateSchemaType, UpdateSchemaType],
    Generic[ModelType, DBModelType, CreateSchemaType, UpdateSchemaType, OwnerIdType],
):
    """
    CRUD over rows that each belong to one owner (``OwnedCrudRepositoryProtocol``).

    Every method takes ``owner_id`` as a required keyword argument and puts it in
    the query condition, so another owner's row is answered like a missing one.
    There is no method that reaches a row by ID alone.

    The owner condition is built in one place, ``_owner_scope``.

    Args:
        db_session: SQLAlchemy session.
        db_model: SQLAlchemy model class.
        convert_to_model: Function to convert DB model to Pydantic model.
        convert_to_db_model: Function to convert Pydantic model to DB model data dict.
        owner_field: Name of the model's column that holds the owner. ``create``
            writes ``owner_id`` there whatever the schema says, and ``update``
            never changes it.
        default_load_options: Default SQLAlchemy loader options to apply to queries.
        autocommit: Whether ``create``/``update``/``delete`` commit. Pass False when
            the caller owns the transaction (see ``BaseSessionRepository``).

    Raises:
        ValueError: ``db_model`` has no attribute named ``owner_field``.
    """

    def __init__(
        self,
        db_session: Session,
        db_model: type[DBModelType],
        convert_to_model: Callable[[DBModelType], ModelType],
        convert_to_db_model: Callable[[CreateSchemaType], dict],
        *,
        owner_field: str,
        default_load_options: list[Any] | None = None,
        autocommit: bool = True,
    ):
        super().__init__(
            db_session,
            db_model,
            convert_to_model,
            convert_to_db_model,
            default_load_options,
            autocommit=autocommit,
        )
        if not hasattr(db_model, owner_field):
            raise ValueError(f"{db_model.__name__} has no column {owner_field!r}.")
        self.owner_field = owner_field

    def _owner_scope(self, owner_id: OwnerIdType) -> Scope:
        """
        The condition that limits a query to one owner's rows.

        Raises:
            ValueError: ``owner_id`` is empty or not a string. Comparing the column
                with None would match rows that have no owner.
        """
        if not isinstance(owner_id, str) or not owner_id:
            raise ValueError("owner_id must be a non-empty string.")
        column = getattr(self.db_model, self.owner_field)
        return [cast(ColumnElement[bool], column == owner_id)]

    def get_by_id(
        self,
        item_id: str,
        *,
        owner_id: OwnerIdType,
        load_options: list[Any] | None = None,
    ) -> ModelType | None:
        """Returns the owner's item, or None when it is missing or someone else's."""
        return self._get(item_id, self._owner_scope(owner_id), load_options)

    def get_all(
        self,
        *,
        owner_id: OwnerIdType,
        current: int = 1,
        page_size: int = 10,
        sort: list[tuple[str, str]] | None = None,
        filters: list[CrudFilter] | None = None,
        load_options: list[Any] | None = None,
    ) -> tuple[list[ModelType], int]:
        """
        Returns one page of the owner's items and their total count.

        ``filters`` narrow the owner's items further; they cannot widen the result
        to another owner's.
        """
        return self._list(
            self._owner_scope(owner_id), current, page_size, sort, filters, load_options
        )

    def create(self, schema: CreateSchemaType, *, owner_id: OwnerIdType) -> ModelType:
        """Creates an item that belongs to the owner, whatever owner the schema names."""
        self._owner_scope(owner_id)
        return self._insert(schema, {self.owner_field: owner_id})

    def update(
        self, item_id: str, schema: UpdateSchemaType, *, owner_id: OwnerIdType
    ) -> ModelType | None:
        """Updates the owner's item. The owner itself is never changed."""
        return self._modify(
            item_id,
            schema,
            self._owner_scope(owner_id),
            protected=frozenset({self.owner_field}),
        )

    def delete(self, item_id: str, *, owner_id: OwnerIdType) -> bool:
        """Deletes the owner's item. False when it is missing or someone else's."""
        return self._remove(item_id, self._owner_scope(owner_id))
