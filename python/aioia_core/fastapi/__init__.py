"""FastAPI utilities for AIoIA projects."""

from aioia_core.fastapi.base_crud_router import (
    ANY_QUERY_FIELD,
    AllowedQueryFields,
    BaseCrudRouter,
    DeleteResponse,
    PaginatedResponse,
    SingleItemResponse,
)
from aioia_core.fastapi.base_owned_crud_router import BaseOwnedCrudRouter

__all__ = [
    "ANY_QUERY_FIELD",
    "AllowedQueryFields",
    "BaseCrudRouter",
    "BaseOwnedCrudRouter",
    "PaginatedResponse",
    "SingleItemResponse",
    "DeleteResponse",
]
