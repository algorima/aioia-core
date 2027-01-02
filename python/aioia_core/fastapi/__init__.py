"""FastAPI utilities for AIoIA projects."""

from aioia_core.fastapi.admin_user_dependency import create_admin_user_dependency
from aioia_core.fastapi.base_crud_router import (
    ANY_QUERY_FIELD,
    AllowedQueryFields,
    BaseCrudRouter,
    DeleteResponse,
    PaginatedResponse,
    SingleItemResponse,
)
from aioia_core.fastapi.db_session_dependency import create_db_session_dependency
from aioia_core.fastapi.token_user_dependency import create_token_user_id_dependency
from aioia_core.fastapi.user_role_dependency import create_user_role_dependency

__all__ = [
    "ANY_QUERY_FIELD",
    "AllowedQueryFields",
    "BaseCrudRouter",
    "PaginatedResponse",
    "SingleItemResponse",
    "DeleteResponse",
    "create_admin_user_dependency",
    "create_db_session_dependency",
    "create_token_user_id_dependency",
    "create_user_role_dependency",
]
