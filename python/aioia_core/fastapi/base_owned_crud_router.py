"""CRUD routes over items that each belong to the caller."""

from collections.abc import Callable, Iterator, Sequence
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from aioia_core.errors import RESOURCE_NOT_FOUND, ErrorResponse
from aioia_core.fastapi.base_crud_router import DeleteResponse
from aioia_core.types import ModelType, OwnedRepositoryType

CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)
OwnerIdType = TypeVar("OwnerIdType", bound=str)


def _error_response(description: str) -> dict[str, Any]:
    return {"model": ErrorResponse, "description": description}


_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: _error_response("Authentication failed"),
    404: _error_response("Resource not found"),
    422: _error_response("Validation error"),
}


class BaseOwnedCrudRouter(
    Generic[
        ModelType, CreateSchemaType, UpdateSchemaType, OwnedRepositoryType, OwnerIdType
    ]
):
    """
    FastAPI CRUD router for items that each belong to the caller.

    Every route resolves the caller through an owner dependency and passes the
    result to the repository as ``owner_id``, so a route cannot reach an item
    without an owner. Another owner's item gets the same 404 as a missing one.

    ``owner_dependency`` serves the create route. The list, get, update and delete
    routes use ``find_owner_dependency`` when one is given, so that an application
    which creates an owner on first use does not create one just for reading.

    Use ``BaseCrudRouter`` for admin-only routes over every row, and this router
    for routes an end user calls on their own rows.

    The list route takes pagination only. To let clients filter or sort, add a
    route in ``_register_custom_routes`` and declare the fields they may name.
    """

    def __init__(
        self,
        *,
        model_class: type[ModelType],
        create_schema: type[CreateSchemaType],
        update_schema: type[UpdateSchemaType],
        db_dependency: Callable[..., Iterator[Session]],
        repository_factory: Any,
        owner_dependency: Callable[..., OwnerIdType],
        find_owner_dependency: Callable[..., OwnerIdType | None] | None = None,
        resource_name: str,
        tags: Sequence[str],
    ):
        """
        Args:
            model_class: The Pydantic model class for responses
            create_schema: The Pydantic schema class for create operations
            update_schema: The Pydantic schema class for update operations
            db_dependency: FastAPI dependency that yields the request's DB session.
                An owner dependency that reads or writes the database must take its
                session from this same function (``Depends(db_dependency)``).
                FastAPI then gives it and the repository one session, so a row it
                flushes is committed together with the new item.
            repository_factory: Object whose ``create_repository(db_session)``
                returns an ``OwnedCrudRepositoryProtocol`` (for example
                ``BaseOwnedRepositoryFactory`` over a ``BaseOwnedRepository`` subclass)
            owner_dependency: FastAPI dependency that authenticates the request and
                returns the caller's owner ID, or raises ``HTTPException`` (such as
                401) when it cannot tell who the caller is.
            find_owner_dependency: Like ``owner_dependency``, but returns None for a
                caller that has no owner ID yet instead of creating one. The list
                is then empty and single items are 404. Used by every route except
                create. Defaults to ``owner_dependency``.
            resource_name: Name of the resource (for URLs and error messages)
            tags: OpenAPI tags for the endpoints
        """
        self.model_class = model_class
        self.create_schema = create_schema
        self.update_schema = update_schema
        self.repository_factory = repository_factory
        self.resource_name = resource_name
        self.router = APIRouter(tags=list(tags))

        def get_repository(db: Session = Depends(db_dependency)) -> OwnedRepositoryType:
            return self.repository_factory.create_repository(db)

        self.get_db_dep = db_dependency
        self.get_repository_dep = get_repository
        self.get_owner_id_dep = owner_dependency
        self.find_owner_id_dep: Callable[..., OwnerIdType | None] = (
            find_owner_dependency or owner_dependency
        )

        self._register_routes()

    def _register_routes(self) -> None:
        self._register_list_route()
        self._register_create_route()
        self._register_get_route()
        self._register_update_route()
        self._register_delete_route()
        self._register_custom_routes()

    def _not_found(self, item_id: str) -> HTTPException:
        """The one answer for an item that is missing or belongs to someone else."""
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "detail": f"{self.resource_name.title()} not found: {item_id}",
                "code": RESOURCE_NOT_FOUND,
            },
        )

    def _single_item_response_model(self) -> type[BaseModel]:
        model_class = self.model_class

        class SingleItemResponseModel(BaseModel):
            data: model_class  # type: ignore

        return SingleItemResponseModel

    def _register_list_route(self) -> None:
        model_class = self.model_class

        class PaginatedResponseModel(BaseModel):
            data: list[model_class]  # type: ignore
            total: int

        @self.router.get(
            f"/{self.resource_name}",
            response_model=PaginatedResponseModel,
            summary=f"List My {self.resource_name.title()}",
            responses=_ERROR_RESPONSES,
        )
        async def list_items(
            current: int = Query(1, ge=1, description="Current page number"),
            page_size: int = Query(
                10, alias="pageSize", ge=1, le=100, description="Items per page"
            ),
            owner_id: OwnerIdType | None = Depends(self.find_owner_id_dep),
            repository: OwnedRepositoryType = Depends(self.get_repository_dep),
        ):
            if owner_id is None:
                return PaginatedResponseModel(data=[], total=0)
            items, total = repository.get_all(
                owner_id=owner_id, current=current, page_size=page_size
            )
            return PaginatedResponseModel(data=items, total=total)

    def _register_create_route(self) -> None:
        create_schema_class = self.create_schema
        response_model = self._single_item_response_model()

        @self.router.post(
            f"/{self.resource_name}",
            response_model=response_model,
            status_code=status.HTTP_201_CREATED,
            summary=f"Create My {self.resource_name.title()}",
            responses=_ERROR_RESPONSES,
        )
        async def create_item(
            item_data: create_schema_class = Body(...),  # type: ignore
            owner_id: OwnerIdType = Depends(self.get_owner_id_dep),
            repository: OwnedRepositoryType = Depends(self.get_repository_dep),
        ):
            return response_model(data=repository.create(item_data, owner_id=owner_id))

    def _register_get_route(self) -> None:
        response_model = self._single_item_response_model()

        @self.router.get(
            f"/{self.resource_name}/{{item_id}}",
            response_model=response_model,
            summary=f"Get My {self.resource_name.title()}",
            responses=_ERROR_RESPONSES,
        )
        async def get_item(
            item_id: str,
            owner_id: OwnerIdType | None = Depends(self.find_owner_id_dep),
            repository: OwnedRepositoryType = Depends(self.get_repository_dep),
        ):
            item = (
                None
                if owner_id is None
                else repository.get_by_id(item_id, owner_id=owner_id)
            )
            if item is None:
                raise self._not_found(item_id)
            return response_model(data=item)

    def _register_update_route(self) -> None:
        update_schema_class = self.update_schema
        response_model = self._single_item_response_model()

        @self.router.patch(
            f"/{self.resource_name}/{{item_id}}",
            response_model=response_model,
            summary=f"Update My {self.resource_name.title()}",
            responses=_ERROR_RESPONSES,
        )
        async def update_item(
            item_id: str,
            item_data: update_schema_class = Body(...),  # type: ignore
            owner_id: OwnerIdType | None = Depends(self.find_owner_id_dep),
            repository: OwnedRepositoryType = Depends(self.get_repository_dep),
        ):
            item = (
                None
                if owner_id is None
                else repository.update(item_id, item_data, owner_id=owner_id)
            )
            if item is None:
                raise self._not_found(item_id)
            return response_model(data=item)

    def _register_delete_route(self) -> None:
        @self.router.delete(
            f"/{self.resource_name}/{{item_id}}",
            response_model=DeleteResponse,
            summary=f"Delete My {self.resource_name.title()}",
            responses=_ERROR_RESPONSES,
        )
        async def delete_item(
            item_id: str,
            owner_id: OwnerIdType | None = Depends(self.find_owner_id_dep),
            repository: OwnedRepositoryType = Depends(self.get_repository_dep),
        ):
            if owner_id is None or not repository.delete(item_id, owner_id=owner_id):
                raise self._not_found(item_id)
            return DeleteResponse(
                data={
                    "id": item_id,
                    "type": self.resource_name,
                    "metadata": {"deletedAt": datetime.now(timezone.utc).isoformat()},
                }
            )

    def _register_custom_routes(self) -> None:
        """Register custom routes. Override in subclasses if needed."""

    def get_router(self) -> APIRouter:
        """Get the configured router"""
        return self.router
