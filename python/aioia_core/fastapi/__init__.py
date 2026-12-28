"""FastAPI utilities for AIoIA projects."""

from aioia_core.fastapi.base_crud_router import (
    ANY_QUERY_FIELD,
    AllowedQueryFields,
    BaseCrudRouter,
    DeleteResponse,
    PaginatedResponse,
    SingleItemResponse,
)

__all__ = [
    "ANY_QUERY_FIELD",
    "AllowedQueryFields",
    "BaseCrudRouter",
    "PaginatedResponse",
    "SingleItemResponse",
    "DeleteResponse",
]
