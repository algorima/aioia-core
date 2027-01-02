"""FastAPI dependency that looks up the role of the request's user."""

from collections.abc import Callable, Iterator

import sentry_sdk
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from aioia_core.auth import UserInfoProvider, UserRole
from aioia_core.errors import INVALID_TOKEN


def read_user_role(
    user_id: str, db: Session, user_info_provider: UserInfoProvider
) -> UserRole:
    """
    Return the user's role, or raise 401 for a user that does not exist.

    Also sets the Sentry user context.
    """
    user_info = user_info_provider.get_user_info(user_id, db)
    if user_info is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "detail": "User associated with token not found",
                "code": INVALID_TOKEN,
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Set user context for monitoring tools (Sentry, DataDog, etc.)
    sentry_user = {
        "id": user_info.user_id,
        "username": user_info.username,
    }
    if user_info.email is not None:
        sentry_user["email"] = user_info.email
    sentry_sdk.set_user(sentry_user)

    return user_info.role


def create_user_role_dependency(
    *,
    user_id_dependency: Callable[..., str | None],
    db_dependency: Callable[..., Iterator[Session]],
    user_info_provider: UserInfoProvider,
) -> Callable[..., UserRole | None]:
    """
    Create a dependency that returns the role of the request's user.

    It returns None for a request without a user and raises 401 for a user that
    does not exist. Create it once and pass the same function everywhere it is
    needed, so that one request looks the user up once.

    Args:
        user_id_dependency: Gives the request's user ID or None, such as the
            result of ``create_token_user_id_dependency``
        db_dependency: The request's session dependency, such as the result of
            ``create_db_session_dependency``
        user_info_provider: Looks up the user
    """

    def get_user_role(
        user_id: str | None = Depends(user_id_dependency),
        db: Session = Depends(db_dependency),
    ) -> UserRole | None:
        if not user_id:
            return None
        return read_user_role(user_id, db, user_info_provider)

    return get_user_role
