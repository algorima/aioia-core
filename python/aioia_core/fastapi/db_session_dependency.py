"""FastAPI dependency that gives a request its database session."""

from collections.abc import Callable, Iterator

from sqlalchemy.orm import Session


def create_db_session_dependency(
    db_session_factory: Callable[[], Session],
) -> Callable[[], Iterator[Session]]:
    """
    Create a dependency that opens a session and closes it after the request.

    Create it once and pass the same function everywhere it is needed. FastAPI
    gives one request one session only when the dependants name the same function.

    Args:
        db_session_factory: Opens a session, such as a SQLAlchemy ``sessionmaker``
    """

    def get_db() -> Iterator[Session]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    return get_db
