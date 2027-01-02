import json
import warnings
from collections.abc import Callable, Iterator, Sequence
from collections.abc import Set as AbstractSet
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Final, Generic, Literal, TypeVar, cast, overload

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from humps import decamelize
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from aioia_core.auth import UserInfoProvider, UserRole
from aioia_core.errors import (
    INVALID_QUERY_PARAMS,
    RESOURCE_CREATION_FAILED,
    RESOURCE_NOT_FOUND,
    RESOURCE_UPDATE_FAILED,
    ErrorResponse,
)
from aioia_core.factories import BaseRepositoryFactory
from aioia_core.fastapi.admin_user_dependency import (
    create_admin_user_dependency,
    reject_non_admin,
)
from aioia_core.fastapi.db_session_dependency import create_db_session_dependency
from aioia_core.fastapi.token_user_dependency import (
    TOKEN_TYPE_CLAIMS as _TOKEN_TYPE_CLAIMS,
)
from aioia_core.fastapi.token_user_dependency import (
    optional_security,
    read_user_id_from_token,
    validate_jwt_option,
)
from aioia_core.fastapi.user_role_dependency import read_user_role
from aioia_core.types import (
    CrudFilter,
    DatabaseRepositoryProtocol,
    ModelType,
    RepositoryType,
    is_conditional_filter,
    is_logical_filter,
)

# TypeVar for _create_repository_dependency_from_factory method
FactoryRepositoryType = TypeVar(
    "FactoryRepositoryType", bound=DatabaseRepositoryProtocol
)

security = HTTPBearer()

# Still importable from this module, where it used to be defined
TOKEN_TYPE_CLAIMS = _TOKEN_TYPE_CLAIMS


class _QueryFieldAccess(Enum):
    ANY = "any"


# Passed as ``allowed_fields`` where the caller may filter and sort by every column,
# such as an admin-only list. It is a named value so that opening a list to every
# column is visible in the code that does it.
ANY_QUERY_FIELD: Final = _QueryFieldAccess.ANY

AllowedQueryFields = AbstractSet[str] | Literal[_QueryFieldAccess.ANY]


class PaginatedResponse(BaseModel, Generic[ModelType]):
    """Generic paginated response model"""

    data: list[ModelType]
    total: int


class SingleItemResponse(BaseModel, Generic[ModelType]):
    """Generic single item response model"""

    data: ModelType


class DeleteResponse(BaseModel):
    """Delete operation response model"""

    data: dict[str, Any]


# TypeVar design decision: No contravariance for concrete router implementation
#
# Contravariance is required for Protocol definitions (interfaces) to enable
# correct subtype relationships in Protocol parameters. However, concrete generic
# classes like BaseCrudRouter do NOT need contravariance because:
#
# 1. YAGNI (You Aren't Gonna Need It): Contravariance adds complexity without
#    providing value for concrete implementations. The router binds to specific
#    types at instantiation.
#
# 2. Simplicity: Invariant TypeVars are easier to understand and reason about.
#    Type checker errors are clearer when variance doesn't come into play.
#
# 3. Occam's Razor: The simplest solution that works is preferable. Original
#    implementation worked fine without contravariance.
#
# Note: aioia_core/protocols.py DOES use contravariance for Protocol definitions,
# which is correct per PEP 544. The distinction is: Protocols (interfaces) need
# contravariance, concrete classes (implementations) don't.
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseCrudRouter(
    Generic[ModelType, CreateSchemaType, UpdateSchemaType, RepositoryType]
):
    # pylint: disable=too-many-instance-attributes
    """
    Base FastAPI CRUD router with admin authorization.

    This base class provides complete CRUD operations that require admin privileges.
    The application says who is an administrator through ``admin_dependency``.
    """

    @overload
    def __init__(  # pylint: disable=too-many-arguments
        self,
        model_class: type[ModelType],
        create_schema: type[CreateSchemaType],
        update_schema: type[UpdateSchemaType],
        *,
        db_dependency: Callable[..., Iterator[Session]],
        admin_dependency: Callable[..., Any] | None = None,
        resource_name: str,
        tags: Sequence[str],
        repository_factory: Any,
    ) -> None: ...

    # Deprecated form, to be removed in 6.0
    @overload
    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        model_class: type[ModelType],
        create_schema: type[CreateSchemaType],
        update_schema: type[UpdateSchemaType],
        db_session_factory: sessionmaker,
        user_info_provider: UserInfoProvider | None,
        jwt_secret_key: str | None,
        resource_name: str,
        tags: Sequence[str],
        repository_factory: Any = None,
        manager_factory: Any = None,
        *,
        jwt_audience: str | None = None,
        jwt_accepted_token_type: str | None = None,
    ) -> None: ...

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        self,
        model_class: type[ModelType],
        create_schema: type[CreateSchemaType],
        update_schema: type[UpdateSchemaType],
        db_session_factory: sessionmaker | None = None,
        user_info_provider: UserInfoProvider | None = None,
        jwt_secret_key: str | None = None,
        resource_name: str | None = None,
        tags: Sequence[str] | None = None,
        repository_factory: Any = None,
        manager_factory: Any = None,  # Deprecated
        *,
        db_dependency: Callable[..., Iterator[Session]] | None = None,
        admin_dependency: Callable[..., Any] | None = None,
        jwt_audience: str | None = None,
        jwt_accepted_token_type: str | None = None,
    ) -> None:
        """
        Initialize the CRUD router with concrete schema types and admin authorization.

        Pass ``db_dependency`` and ``admin_dependency``. The arguments marked
        deprecated below are the other way to give the router a session and an
        administrator check. They warn, will be removed in 6.0, and cannot be
        mixed with these two.

        A router built with ``db_dependency`` does not know about users, so it has
        no ``get_current_user_id_dep``, ``get_current_user_role_dep``,
        ``db_session_factory``, ``user_info_provider`` or ``jwt_*`` attributes. A
        subclass that needs them receives its own.

        Args:
            model_class: The Pydantic model class for responses
            create_schema: The Pydantic schema class for create operations
            update_schema: The Pydantic schema class for update operations
            db_dependency: FastAPI dependency that yields the request's DB session,
                such as the result of ``create_db_session_dependency``. An
                ``admin_dependency`` that reads the database shares that session
                when it depends on this same function.
            admin_dependency: FastAPI dependency that lets an administrator
                through and raises ``HTTPException`` for anyone else, such as the
                result of ``create_admin_user_dependency``. Without it every admin
                route answers 403.
            db_session_factory: (Deprecated) SQLAlchemy session factory
            repository_factory: Factory for creating database repositories
            user_info_provider: (Deprecated) Provider for user information lookup
                (None = no auth)
            jwt_secret_key: (Deprecated) JWT secret key for authentication
            resource_name: Name of the resource (for URLs and error messages)
            tags: OpenAPI tags for the endpoints
            manager_factory: (Deprecated) Use repository_factory instead
            jwt_audience: (Deprecated) The one audience this router accepts. A token whose
                ``aud`` claim does not include it is rejected. A token with no
                ``aud`` claim is still accepted, so issuers can add ``aud``
                gradually. None (default) expects no audience, so python-jose
                rejects every token that carries an ``aud`` claim.
            jwt_accepted_token_type: (Deprecated) The only value this router accepts in the
                claims that name a token's kind: ``type`` (written by
                flask-jwt-extended) and ``token_type`` (written by a consumer's
                own authorization server).
                A token that carries either claim with any other value, null
                included, is rejected, so a token that carries both needs the
                accepted value in both. A token that carries neither claim is
                still accepted. Any other claim name is not read. None (default)
                does not look at either claim.
        """
        # Handle backwards compatibility
        if manager_factory is not None and repository_factory is None:
            warnings.warn(
                "manager_factory parameter is deprecated, use repository_factory instead",
                DeprecationWarning,
                stacklevel=2,
            )
            repository_factory = manager_factory
        elif manager_factory is not None and repository_factory is not None:
            raise ValueError(
                "Cannot specify both manager_factory and repository_factory"
            )

        if repository_factory is None:
            raise ValueError("repository_factory is required")
        if resource_name is None or tags is None:
            raise TypeError("resource_name and tags are required")

        if db_dependency is not None:
            mixed = {
                "db_session_factory": db_session_factory,
                "user_info_provider": user_info_provider,
                "jwt_secret_key": jwt_secret_key,
                "jwt_audience": jwt_audience,
                "jwt_accepted_token_type": jwt_accepted_token_type,
                "manager_factory": manager_factory,
            }
            names = [name for name, value in mixed.items() if value is not None]
            if names:
                raise ValueError(
                    f"{', '.join(names)} cannot be passed together with db_dependency"
                )
        elif admin_dependency is not None:
            raise ValueError("admin_dependency needs db_dependency")
        elif db_session_factory is None:
            raise ValueError("db_dependency is required")

        # Startup validation: JWT requires user_info_provider
        if jwt_secret_key is not None and user_info_provider is None:
            raise ValueError(
                "user_info_provider is required when jwt_secret_key is provided. "
                "JWT authentication cannot work without a way to look up user information."
            )

        validate_jwt_option("jwt_audience", jwt_audience)
        validate_jwt_option("jwt_accepted_token_type", jwt_accepted_token_type)

        self.model_class = model_class
        self.create_schema = create_schema
        self.update_schema = update_schema
        self.repository_factory = repository_factory
        self.resource_name = resource_name
        self.router = APIRouter(tags=list(tags))

        if db_dependency is None:
            warnings.warn(
                "db_session_factory, user_info_provider and jwt_* are deprecated and "
                "will be removed in 6.0. Pass db_dependency and admin_dependency.",
                DeprecationWarning,
                stacklevel=2,
            )
            assert db_session_factory is not None  # checked above
            self.db_session_factory = db_session_factory
            self.user_info_provider = user_info_provider
            self.jwt_secret_key = jwt_secret_key
            self.jwt_audience = jwt_audience
            self.jwt_accepted_token_type = jwt_accepted_token_type
            # Create dependency functions to avoid 'self' in FastAPI dependencies
            self._create_auth_dependencies()
        else:
            self.get_db_dep = db_dependency
            self.get_admin_user_dep = admin_dependency or reject_non_admin

        # Create the repository dependency on the session dependency chosen above
        self._create_repository_dependency()

        # Register routes
        self._register_routes()

    def _create_auth_dependencies(self):
        """Create dependency functions that FastAPI can properly handle"""

        # Reads self.db_session_factory on each request, not once here
        get_db = create_db_session_dependency(
            lambda: self.db_session_factory()  # pylint: disable=unnecessary-lambda
        )

        def get_user_id_from_token(
            credentials: HTTPAuthorizationCredentials | None = Depends(
                optional_security
            ),
        ) -> str | None:
            """
            Decodes JWT and returns user_id.
            - Returns user_id if token is valid.
            - Returns None if no token is provided.
            - Raises HTTPException for invalid tokens.
            """
            if not self.jwt_secret_key:
                # Silently fail if key is not configured to avoid breaking public access
                return None
            if not credentials:
                return None

            return read_user_id_from_token(
                credentials.credentials,
                jwt_secret_key=self.jwt_secret_key,
                jwt_audience=self.jwt_audience,
                jwt_accepted_token_type=self.jwt_accepted_token_type,
            )

        def get_current_user_role(
            user_id: str | None = Depends(get_user_id_from_token),
            db: Session = Depends(get_db),
        ) -> UserRole | None:
            """
            Gets the user's role from the database based on user_id from token.
            Also sets user context for monitoring/observability tools.
            - Raises 401 if user_id from token does not exist in the DB.
            """
            if not user_id:
                return None

            if not self.user_info_provider:
                # No user info provider = no authorization check
                return None

            return read_user_role(user_id, db, self.user_info_provider)

        # Store as instance attributes
        self.get_db_dep = get_db
        self.get_current_user_role_dep = get_current_user_role
        self.get_admin_user_dep = create_admin_user_dependency(
            user_id_dependency=get_user_id_from_token,
            user_role_dependency=get_current_user_role,
        )
        self.get_current_user_id_dep = get_user_id_from_token

    def _create_repository_dependency(self):
        def get_repository(db: Session = Depends(self.get_db_dep)) -> RepositoryType:
            """Repository dependency with simplified DB session handling"""
            return self.repository_factory.create_repository(db)

        self._get_repository_dep = get_repository

    @property
    def get_repository_dep(self):
        """Dependency function for getting repository instance."""
        return self._get_repository_dep

    @property
    def get_manager_dep(self):
        """Deprecated alias for get_repository_dep. Use get_repository_dep instead."""
        warnings.warn(
            "get_manager_dep is deprecated. Use get_repository_dep instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._get_repository_dep

    def _create_repository_dependency_from_factory(
        self, factory: BaseRepositoryFactory[FactoryRepositoryType]
    ) -> Callable[..., FactoryRepositoryType]:
        """
        Create a FastAPI dependency from a repository factory.

        This allows creating dependencies for additional repositories (e.g., StudioRepository)
        that share the same DB session with the primary repository.

        Args:
            factory (BaseRepositoryFactory[FactoryRepositoryType]): A repository factory instance.

        Returns:
            A FastAPI dependency function that returns the repository instance.

        Example:
            self.get_studio_repository_dep = self._create_repository_dependency_from_factory(
                studio_repository_factory
            )
        """

        def repository_dependency(db: Session = Depends(self.get_db_dep)):
            return factory.create_repository(db)

        return repository_dependency

    def _register_routes(self) -> None:
        """Register all CRUD routes with concrete type annotations"""
        self._register_list_route()
        self._register_create_route()
        self._register_get_route()
        self._register_update_route()
        self._register_delete_route()
        self._register_custom_routes()

    def _register_list_route(self) -> None:
        """Register list/pagination route with concrete type annotations"""

        model_class = self.model_class

        # Create response model with concrete type using proper Pydantic model creation
        class PaginatedResponseModel(BaseModel):
            data: list[model_class]  # type: ignore
            total: int

        @self.router.get(
            f"/{self.resource_name}",
            response_model=PaginatedResponseModel,
            summary=f"List {self.resource_name.title()} (Admin Only)",
            description=f"Retrieve a paginated list of {self.resource_name}. Requires admin privileges.",
            responses={
                401: {"model": ErrorResponse, "description": "Authentication failed"},
                422: {"model": ErrorResponse, "description": "Validation error"},
                500: {"model": ErrorResponse, "description": "Internal server error"},
            },
        )
        async def list_items(
            current: int = Query(1, ge=1, description="Current page number"),
            page_size: int = Query(
                10, alias="pageSize", ge=1, le=100, description="Items per page"
            ),
            sort_param: str | None = Query(
                None,
                alias="sort",
                description='Sorting criteria in JSON format. Array of [field, order] pairs. Example: [["createdAt","desc"], ["name","asc"]]',
                example='[["createdAt","desc"]]',
            ),
            filters_param: str | None = Query(
                None,
                alias="filters",
                description="Filter conditions (JSON format)",
            ),
            _admin_user: None = Depends(self.get_admin_user_dep),
            repository: RepositoryType = Depends(self.get_repository_dep),
        ):
            sort_list, filter_list = self._parse_query_params(
                sort_param, filters_param, allowed_fields=ANY_QUERY_FIELD
            )

            items, total = repository.get_all(
                current=current,
                page_size=page_size,
                sort=sort_list,
                filters=filter_list,
            )
            return PaginatedResponseModel(data=items, total=total)

    def _register_create_route(
        self,
        auth_dependency: Callable[..., str] | None = None,
    ) -> None:
        """
        Register create route with concrete type annotations.

        Args:
            auth_dependency: Custom authentication dependency. If None, uses admin-only auth.
                           Must return user_id (str) on success, or raise HTTPException on failure.
        """
        # Use admin-only auth by default
        if auth_dependency is None:
            auth_dependency = self.get_admin_user_dep

        model_class = self.model_class
        create_schema_class = self.create_schema

        # Create response model with concrete type using proper Pydantic model creation
        class SingleItemResponseModel(BaseModel):
            data: model_class  # type: ignore

        @self.router.post(
            f"/{self.resource_name}",
            response_model=SingleItemResponseModel,
            status_code=status.HTTP_201_CREATED,
            summary=f"Create {self.resource_name.title()}",
            description=f"Create a new {self.resource_name} record.",
            responses={
                401: {"model": ErrorResponse, "description": "Authentication failed"},
                422: {"model": ErrorResponse, "description": "Validation error"},
                500: {"model": ErrorResponse, "description": "Internal server error"},
            },
        )
        async def create_item(
            item_data: create_schema_class = Body(...),  # type: ignore
            repository: RepositoryType = Depends(self.get_repository_dep),
            _auth: str = Depends(auth_dependency),
        ):
            created_item = repository.create(item_data)
            if not created_item:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail={
                        "detail": f"Failed to create {self.resource_name}",
                        "code": RESOURCE_CREATION_FAILED,
                    },
                )
            return SingleItemResponseModel(data=created_item)

    def _register_get_route(self) -> None:
        """Register single item get route with concrete type annotations"""

        model_class = self.model_class

        # Create response model with concrete type using proper Pydantic model creation
        class SingleItemResponseModel(BaseModel):
            data: model_class  # type: ignore

        @self.router.get(
            f"/{self.resource_name}/{{item_id}}",
            response_model=SingleItemResponseModel,
            summary=f"Get {self.resource_name.title()} (Admin Only)",
            description=f"Retrieve a specific {self.resource_name} by ID. Requires admin privileges.",
            responses={
                401: {"model": ErrorResponse, "description": "Authentication failed"},
                404: {"model": ErrorResponse, "description": "Resource not found"},
                422: {"model": ErrorResponse, "description": "Validation error"},
                500: {"model": ErrorResponse, "description": "Internal server error"},
            },
        )
        async def get_item(
            item_id: str,
            _admin_user: None = Depends(self.get_admin_user_dep),
            repository: RepositoryType = Depends(self.get_repository_dep),
        ):
            item = self._get_item_or_404(repository, item_id)
            return SingleItemResponseModel(data=item)

    def _register_update_route(self) -> None:
        """Register update route with concrete type annotations"""

        model_class = self.model_class
        update_schema_class = self.update_schema

        # Create response model with concrete type using proper Pydantic model creation
        class SingleItemResponseModel(BaseModel):
            data: model_class  # type: ignore

        @self.router.patch(
            f"/{self.resource_name}/{{item_id}}",
            response_model=SingleItemResponseModel,
            summary=f"Update {self.resource_name.title()} (Admin Only)",
            description=f"Partially update a specific {self.resource_name} by ID. Only provided fields will be updated. Requires admin privileges.",
            responses={
                401: {"model": ErrorResponse, "description": "Authentication failed"},
                404: {"model": ErrorResponse, "description": "Resource not found"},
                422: {"model": ErrorResponse, "description": "Validation error"},
                500: {"model": ErrorResponse, "description": "Internal server error"},
            },
        )
        async def update_item(
            item_id: str,
            item_data: update_schema_class = Body(...),  # type: ignore
            _admin_user: None = Depends(self.get_admin_user_dep),
            repository: RepositoryType = Depends(self.get_repository_dep),
        ):
            updated_item = repository.update(item_id, item_data)
            if not updated_item:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "detail": f"{self.resource_name.title()} not found or update failed: {item_id}",
                        "code": RESOURCE_UPDATE_FAILED,
                    },
                )
            return SingleItemResponseModel(data=updated_item)

    def _register_delete_route(self) -> None:
        """Register delete route"""

        @self.router.delete(
            f"/{self.resource_name}/{{item_id}}",
            response_model=DeleteResponse,
            status_code=status.HTTP_200_OK,
            summary=f"Delete {self.resource_name.title()} (Admin Only)",
            description=f"Delete a specific {self.resource_name} by ID. Requires admin privileges.",
            responses={
                401: {"model": ErrorResponse, "description": "Authentication failed"},
                404: {"model": ErrorResponse, "description": "Resource not found"},
                422: {"model": ErrorResponse, "description": "Validation error"},
                500: {"model": ErrorResponse, "description": "Internal server error"},
            },
        )
        async def delete_item(
            item_id: str,
            _admin_user: None = Depends(self.get_admin_user_dep),
            repository: RepositoryType = Depends(self.get_repository_dep),
        ):
            if not repository.delete(item_id):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "detail": f"{self.resource_name.title()} not found or already deleted: {item_id}",
                        "code": RESOURCE_NOT_FOUND,
                    },
                )

            return DeleteResponse(
                data={
                    "id": item_id,
                    "type": self.resource_name,
                    "metadata": {
                        "deletedAt": datetime.now(timezone.utc).isoformat(),
                    },
                }
            )

    def _get_item_or_404(self, repository: RepositoryType, item_id: str) -> ModelType:
        """Get item by ID or raise 404 HTTPException if not found."""
        item = repository.get_by_id(item_id)
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "detail": f"{self.resource_name.title()} not found: {item_id}",
                    "code": RESOURCE_NOT_FOUND,
                },
            )
        return item

    def _decamelize_filter_fields(self, filters: list[CrudFilter]) -> list[CrudFilter]:
        """Recursively traverses the filter structure and decamelizes field names."""
        processed_filters: list[Any] = []
        for filter_item in filters:
            if is_conditional_filter(filter_item):
                processed_filters.append(
                    {
                        **filter_item,
                        "value": self._decamelize_filter_fields(filter_item["value"]),
                    }
                )
            elif is_logical_filter(filter_item):
                processed_filters.append(
                    {
                        **filter_item,
                        "field": decamelize(filter_item["field"]),
                    }
                )
            else:
                processed_filters.append(filter_item)

        return cast(list[CrudFilter], processed_filters)

    @staticmethod
    def _invalid_query(detail: str) -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"detail": detail, "code": INVALID_QUERY_PARAMS},
        )

    def _ensure_filter_fields_allowed(
        self, filters: Any, allowed_fields: AbstractSet[str]
    ) -> None:
        """Raise 400 unless every condition, however nested, names an allowed field."""
        if not isinstance(filters, list):
            raise self._invalid_query("A filter group's 'value' must be a list")
        for item in filters:
            if not isinstance(item, dict):
                raise self._invalid_query("Each filter must be an object")
            # The repository tells the two kinds apart with the same guards, so an item
            # cannot be read one way here and another way there.
            condition = cast(CrudFilter, item)
            if is_logical_filter(condition):
                field = condition["field"]
                if (
                    not isinstance(field, str)
                    or decamelize(field) not in allowed_fields
                ):
                    raise self._invalid_query(f"Filtering by '{field}' is not allowed")
            elif is_conditional_filter(condition):
                self._ensure_filter_fields_allowed(
                    condition.get("value"), allowed_fields
                )
            else:
                raise self._invalid_query(
                    "Each filter needs a 'field' or an 'operator'"
                )

    def _parse_query_params(
        self,
        sort_param: str | None,
        filters_param: str | None,
        *,
        allowed_fields: AllowedQueryFields,
    ) -> tuple[list | None, list | None]:
        """
        Parse the client's sort and filters and check which fields they name.

        The repository filters and sorts by any column of the model, and a column
        that is left out of the response still shows through the total and the order
        of the results. Conditions the server adds itself, such as ownership, belong
        after this call and are not subject to ``allowed_fields``.

        Args:
            sort_param: The raw ``sort`` query parameter.
            filters_param: The raw ``filters`` query parameter.
            allowed_fields: The snake_case fields the client may name, and-or groups
                included. An empty set allows none. ``ANY_QUERY_FIELD`` allows every
                column and is meant for callers who may see every column.

        Raises:
            HTTPException: 400 when a parameter is malformed or names another field.
            TypeError: ``allowed_fields`` is neither a set nor ``ANY_QUERY_FIELD``.
            ValueError: ``allowed_fields`` holds a name that is not a non-empty
                snake_case string. Client fields are compared in snake_case, so
                such a name would never match and the field would stay refused.
        """
        if allowed_fields is not ANY_QUERY_FIELD and not isinstance(
            allowed_fields, AbstractSet
        ):
            raise TypeError("allowed_fields must be a set or ANY_QUERY_FIELD.")
        if allowed_fields is not ANY_QUERY_FIELD:
            for name in allowed_fields:
                if not isinstance(name, str) or not name:
                    raise ValueError(
                        f"allowed_fields must hold non-empty strings, got {name!r}."
                    )
                if decamelize(name) != name:
                    raise ValueError(
                        "allowed_fields must hold snake_case names: "
                        f"declare {decamelize(name)!r} instead of {name!r}."
                    )

        sort_list = None
        filter_list = None

        if sort_param:
            try:
                sort_data = json.loads(sort_param)
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "detail": "'sort' parameter must be a valid JSON string",
                        "code": INVALID_QUERY_PARAMS,
                    },
                ) from e

            if not (
                isinstance(sort_data, list)
                and all(
                    isinstance(item, list)
                    and len(item) == 2
                    and isinstance(item[0], str)
                    and item[1] in {"asc", "desc"}
                    for item in sort_data
                )
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "detail": '\'sort\' parameter format must be [["field", "asc|desc"], ...]. Example: [["name", "asc"], ["createdAt", "desc"]]',
                        "code": INVALID_QUERY_PARAMS,
                    },
                )

            sort_list = [(decamelize(s[0]), s[1]) for s in sort_data]
            if allowed_fields is not ANY_QUERY_FIELD:
                for field, _ in sort_list:
                    if field not in allowed_fields:
                        raise self._invalid_query(
                            f"Sorting by '{field}' is not allowed"
                        )

        if filters_param:
            try:
                filter_data = json.loads(filters_param)
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "detail": "'filters' parameter must be a valid JSON string",
                        "code": INVALID_QUERY_PARAMS,
                    },
                ) from e

            if not isinstance(filter_data, list):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "detail": "'filters' parameter must be a list of filter objects.",
                        "code": INVALID_QUERY_PARAMS,
                    },
                )

            if allowed_fields is not ANY_QUERY_FIELD:
                self._ensure_filter_fields_allowed(filter_data, allowed_fields)
            filter_list = self._decamelize_filter_fields(filter_data)

        return sort_list, filter_list

    def _register_custom_routes(self) -> None:
        """Register custom routes. Override in subclasses if needed."""

    def get_router(self) -> APIRouter:
        """Get the configured router"""
        return self.router
