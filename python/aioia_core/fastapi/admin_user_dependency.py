"""FastAPI dependencies that let only administrators through."""

from collections.abc import Callable
from typing import NoReturn

from fastapi import Depends, HTTPException, status

from aioia_core.auth import UserRole
from aioia_core.errors import FORBIDDEN


def reject_non_admin() -> NoReturn:
    """Raise the 403 that a caller who is not an administrator gets."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "detail": "Admin access required",
            "code": FORBIDDEN,
        },
    )


def create_admin_user_dependency(
    *,
    user_id_dependency: Callable[..., str | None],
    user_role_dependency: Callable[..., UserRole | None],
) -> Callable[..., str]:
    """
    Create a dependency that returns the user ID of an administrator.

    Any other request, with or without a user, gets 403.

    Args:
        user_id_dependency: The one ``user_role_dependency`` was created with
        user_role_dependency: Such as the result of ``create_user_role_dependency``
    """

    def get_admin_user(
        user_id: str | None = Depends(user_id_dependency),
        role: UserRole | None = Depends(user_role_dependency),
    ) -> str:
        if role != UserRole.ADMIN:
            reject_non_admin()
        # A user without an ID has no role
        assert user_id is not None, "Admin user must have user_id"
        return user_id

    return get_admin_user
