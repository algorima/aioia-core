"""FastAPI dependency that reads the user ID from a bearer access token."""

from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from aioia_core.errors import INVALID_TOKEN

optional_security = HTTPBearer(auto_error=False)

# Names of the claims that tell access tokens apart from other token kinds (for
# example refresh tokens). Issuers disagree on the name: flask-jwt-extended writes
# ``type`` and a consumer's own authorization server writes ``token_type``. See
# BaseCrudRouter's ``jwt_accepted_token_type``.
TOKEN_TYPE_CLAIMS = ("type", "token_type")


def validate_jwt_option(name: str, value: str | None) -> None:
    """Reject a JWT option value that cannot be what the caller meant.

    An empty string is almost always an unset setting, and it does not switch the
    check off. If it were accepted:

    - As an audience, python-jose would compare ``""`` like any other value. A
      token with no ``aud``, with ``aud`` equal to ``""`` or with a list of
      strings that contains ``""`` would pass. Every other token that carries
      ``aud`` would get 401, a ``[]`` or a malformed ``aud`` included. Compared
      with no audience, the only difference is for ``aud`` equal to ``""`` and
      for the lists of strings that contain it, which pass instead of getting 401.
    - As an accepted token type, a token with a ``type`` or ``token_type`` claim
      whose value is not ``""`` would get 401. A token with no such claim passes.

    A list is not a string either. As an audience python-jose would raise on
    every request, tokens without ``aud`` included. As an accepted token type,
    a kind claim that is not an equal list would get 401, because the claim is
    compared with ``!=``, and a token with no kind claim passes.
    """
    if value is None:
        return
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string when provided.")


def read_user_id_from_token(
    token: str,
    *,
    jwt_secret_key: str,
    jwt_audience: str | None,
    jwt_accepted_token_type: str | None,
) -> str:
    """Return the token's ``sub``, or raise 401 for a token that is not accepted."""
    try:
        payload = jwt.decode(
            token,
            jwt_secret_key,
            algorithms=["HS256"],
            audience=jwt_audience,
        )
        if jwt_accepted_token_type is not None:
            for claim in TOKEN_TYPE_CLAIMS:
                if claim in payload and payload[claim] != jwt_accepted_token_type:
                    raise JWTError(f"Unexpected '{claim}' claim in token")
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise JWTError("No 'sub' claim in token")
        return user_id
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "detail": "Invalid authentication credentials",
                "code": INVALID_TOKEN,
            },
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def create_token_user_id_dependency(
    jwt_secret_key: str,
    *,
    jwt_audience: str | None = None,
    jwt_accepted_token_type: str | None = None,
) -> Callable[..., str | None]:
    """
    Create a dependency that returns the user ID of the request's bearer token.

    It returns None for a request without a token and raises 401 for a token that
    is not accepted. It does not look the user up, so a route that needs a signed
    in user must raise for None, and one that must reject deleted accounts has to
    check that itself.

    Args:
        jwt_secret_key: HS256 secret the access tokens are signed with
        jwt_audience: Same rule as ``BaseCrudRouter``'s ``jwt_audience``
        jwt_accepted_token_type: Same rule as ``BaseCrudRouter``'s
            ``jwt_accepted_token_type``
    """
    if not jwt_secret_key:
        raise ValueError("jwt_secret_key must be a non-empty string.")
    validate_jwt_option("jwt_audience", jwt_audience)
    validate_jwt_option("jwt_accepted_token_type", jwt_accepted_token_type)

    def get_user_id(
        credentials: HTTPAuthorizationCredentials | None = Depends(optional_security),
    ) -> str | None:
        if not credentials:
            return None
        return read_user_id_from_token(
            credentials.credentials,
            jwt_secret_key=jwt_secret_key,
            jwt_audience=jwt_audience,
            jwt_accepted_token_type=jwt_accepted_token_type,
        )

    return get_user_id
