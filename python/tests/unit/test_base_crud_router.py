import inspect
import json
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from aioia_core.auth import UserInfo, UserRole
from aioia_core.errors import FORBIDDEN, INVALID_QUERY_PARAMS, INVALID_TOKEN
from aioia_core.fastapi import BaseCrudRouter
from aioia_core.testing.crud_fixtures import (
    Base,
    TestCreate,
    TestModel,
    TestRepository,
    TestRepositoryFactory,
    TestUpdate,
)

SECRET = "test-secret-key"


def make_jwt(sub: str = "admin_user"):
    return jwt.encode(
        {"sub": sub, "exp": datetime.utcnow() + timedelta(minutes=10)},
        SECRET,
        algorithm="HS256",
    )


class MockUserInfoProvider:
    """Mock user info provider for testing"""

    _users = {
        "admin_user": UserInfo(
            user_id="admin_user",
            username="admin",
            nickname="Admin User",
            email="admin@test.com",
            role=UserRole.ADMIN,
        ),
        "regular_user": UserInfo(
            user_id="regular_user",
            username="user",
            nickname="Regular User",
            email="user@test.com",
            role=UserRole.USER,
        ),
    }

    def get_user_info(
        self, user_id: str, db: Session  # pylint: disable=unused-argument
    ) -> UserInfo | None:
        """Return user info based on user_id"""
        return self._users.get(user_id)


class TestBaseCrudRouter(unittest.TestCase):
    """Test class for BaseCrudRouter with admin authorization"""

    db_path: str

    def setUp(self):
        """Set up a new DB and FastAPI app for each test."""
        # Create a temporary SQLite file that gets cleaned up automatically.
        # The 'with' statement ensures the file handle is closed properly.
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as temp_db:
            self.db_path = temp_db.name

        # Schedule the cleanup of the temporary file.
        # This will run even if the test fails.
        self.addCleanup(Path(self.db_path).unlink, missing_ok=True)

        self.engine = create_engine(
            f"sqlite:///{self.db_path}", connect_args={"check_same_thread": False}
        )

        # Create tables
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)

        self.repository_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=self.SessionLocal
        )
        self.user_info_provider = MockUserInfoProvider()

        # Create router
        self.router = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.SessionLocal,
            repository_factory=self.repository_factory,
            user_info_provider=self.user_info_provider,
            jwt_secret_key=SECRET,
            resource_name="test-items",
            tags=["TestItems"],
        ).get_router()

        # Create FastAPI app
        app = FastAPI()
        app.include_router(self.router)
        self.test_client = TestClient(app)

    def tearDown(self):
        """Drop all tables and dispose engine after each test."""
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def admin_auth_header(self):
        """Return Authorization header with admin JWT token."""
        return {"Authorization": f"Bearer {make_jwt('admin_user')}"}

    def user_auth_header(self):
        """Return Authorization header with regular user JWT token."""
        return {"Authorization": f"Bearer {make_jwt('regular_user')}"}

    def test_admin_can_access_all_endpoints(self):
        """Test that admin users can access all CRUD endpoints."""
        # Create
        resp = self.test_client.post(
            "/test-items", json={"name": "foo"}, headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()["data"]
        assert data is not None
        self.assertIsInstance(data["id"], str)
        self.assertEqual(data["name"], "foo")
        item_id = data["id"]
        assert item_id is not None

        # Get single item
        resp = self.test_client.get(
            f"/test-items/{item_id}", headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        self.assertEqual(data["id"], item_id)
        self.assertEqual(data["name"], "foo")

        # Get list
        resp = self.test_client.get("/test-items", headers=self.admin_auth_header())
        self.assertEqual(resp.status_code, 200)
        result = resp.json()
        self.assertEqual(result["total"], 1)
        self.assertIsInstance(result["data"], list)
        assert result["data"] is not None
        self.assertEqual(result["data"][0]["id"], item_id)

        # Update
        resp = self.test_client.patch(
            f"/test-items/{item_id}",
            json={"name": "bar"},
            headers=self.admin_auth_header(),
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        self.assertEqual(data["name"], "bar")

        # Delete
        resp = self.test_client.delete(
            f"/test-items/{item_id}", headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 200)

    def check_forbidden(self, method: str, url: str, **kwargs):
        """Helper to check for 403 Forbidden responses."""
        resp = self.test_client.request(
            method, url, headers=self.user_auth_header(), **kwargs
        )
        self.assertEqual(resp.status_code, 403)
        error_details = resp.json()
        assert error_details is not None
        self.assertEqual(error_details["detail"]["code"], FORBIDDEN)
        self.assertIn("Admin access required", error_details["detail"]["detail"])

    def test_regular_user_forbidden(self):
        """Test that regular users are forbidden from accessing admin endpoints."""
        self.check_forbidden("POST", "/test-items", json={"name": "foo"})
        self.check_forbidden("GET", "/test-items")
        self.check_forbidden("GET", "/test-items/some-id")
        self.check_forbidden("PATCH", "/test-items/some-id", json={"name": "bar"})
        self.check_forbidden("DELETE", "/test-items/some-id")

    def test_no_auth_unauthorized(self):
        """Test that requests without authentication are forbidden."""
        # When no auth is provided, get_user_id_from_token returns None,
        # get_current_user_role also returns None,
        # which causes get_admin_user to raise a 403 Forbidden error.
        resp = self.test_client.get("/test-items")
        self.assertEqual(resp.status_code, 403)
        error_details = resp.json()["detail"]
        self.assertEqual(error_details["code"], FORBIDDEN)
        self.assertIn("Admin access required", error_details["detail"])

    def test_invalid_token_unauthorized(self):
        """Test that requests with invalid tokens are unauthorized."""
        resp = self.test_client.get(
            "/test-items", headers={"Authorization": "Bearer invalid-token"}
        )
        self.assertEqual(resp.status_code, 401)
        error_details = resp.json()
        assert error_details is not None
        self.assertEqual(error_details["detail"]["code"], INVALID_TOKEN)

    def test_list_with_sorting(self):
        """Test list endpoint with single and multi-field sorting."""
        auth_header = self.admin_auth_header()
        # Create items to sort
        self.test_client.post(
            "/test-items", json={"name": "charlie", "value": 10}, headers=auth_header
        )
        self.test_client.post(
            "/test-items", json={"name": "alpha", "value": 30}, headers=auth_header
        )
        self.test_client.post(
            "/test-items", json={"name": "beta", "value": 20}, headers=auth_header
        )
        self.test_client.post(
            "/test-items", json={"name": "beta", "value": 10}, headers=auth_header
        )

        # Test single field sort ascending
        resp = self.test_client.get(
            '/test-items?sort=[["name", "asc"]]', headers=auth_header
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(
            [item["name"] for item in data], ["alpha", "beta", "beta", "charlie"]
        )

        # Test single field sort descending
        resp = self.test_client.get(
            '/test-items?sort=[["value", "desc"]]', headers=auth_header
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual([item["value"] for item in data], [30, 20, 10, 10])

        # Test multi-field sorting (name asc, value desc)
        resp = self.test_client.get(
            '/test-items?sort=[["name", "asc"], ["value", "desc"]]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(
            [item["name"] for item in data], ["alpha", "beta", "beta", "charlie"]
        )
        self.assertEqual([item["value"] for item in data], [30, 20, 10, 10])

        # Test sorting with camelCase field name
        resp = self.test_client.get(
            '/test-items?sort=[["createdAt", "desc"]]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertGreater(data[0]["createdAt"], data[1]["createdAt"])

    def test_list_pagination_uses_page_size_camel_case_key(self):
        """List endpoint reads the page size from the `pageSize` query key."""
        auth_header = self.admin_auth_header()
        for name in ("alpha", "beta", "charlie"):
            self.test_client.post(
                "/test-items", json={"name": name}, headers=auth_header
            )

        resp = self.test_client.get(
            "/test-items?current=1&pageSize=2", headers=auth_header
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["data"]), 2)
        self.assertEqual(resp.json()["total"], 3)

        resp = self.test_client.get(
            "/test-items?current=2&pageSize=2", headers=auth_header
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["data"]), 1)

        # snake_case `page_size` is not a query key, so the default page size applies.
        resp = self.test_client.get("/test-items?page_size=2", headers=auth_header)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["data"]), 3)

    def test_user_not_found_for_token(self):
        """Test that a 401 is raised if the user for a valid token is not found."""
        auth_header = {"Authorization": f"Bearer {make_jwt('non_existent_user')}"}
        resp = self.test_client.get("/test-items", headers=auth_header)
        self.assertEqual(resp.status_code, 401)
        error_details = resp.json()
        assert error_details is not None
        self.assertEqual(error_details["detail"]["code"], INVALID_TOKEN)
        self.assertIn(
            "User associated with token not found", error_details["detail"]["detail"]
        )

    def test_invalid_sort_param(self):
        """Test invalid sort parameter with admin auth."""
        resp = self.test_client.get(
            "/test-items?sort=notjson", headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 400)
        resp = self.test_client.get(
            "/test-items?sort=[1,2,3]", headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 400)

    def test_invalid_filters_param(self):
        """Test invalid filters parameter with admin auth."""
        # Test case 1: filters parameter is not a valid JSON string
        resp = self.test_client.get(
            "/test-items?filters=not-a-json-string", headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 400)
        detail = resp.json()["detail"]
        self.assertEqual(detail["code"], "INVALID_QUERY_PARAMS")
        self.assertIn(
            "'filters' parameter must be a valid JSON string", detail["detail"]
        )

        # Test case 2: filters parameter is not a list after JSON parsing
        resp = self.test_client.get(
            '/test-items?filters={"key":"value"}', headers=self.admin_auth_header()
        )
        self.assertEqual(resp.status_code, 400)
        detail = resp.json()["detail"]
        self.assertEqual(detail["code"], "INVALID_QUERY_PARAMS")
        self.assertIn(
            "'filters' parameter must be a list of filter objects.", detail["detail"]
        )

    def test_list_with_filters(self):
        """Test list endpoint with various filter operators."""
        auth_header = self.admin_auth_header()
        # Create items to filter
        self.test_client.post(
            "/test-items", json={"name": "alpha", "value": 10}, headers=auth_header
        )
        self.test_client.post(
            "/test-items", json={"name": "beta", "value": 20}, headers=auth_header
        )
        self.test_client.post(
            "/test-items", json={"name": "charlie", "value": None}, headers=auth_header
        )

        # Test 'eq' filter
        resp = self.test_client.get(
            '/test-items?filters=[{"field":"name","operator":"eq","value":"alpha"}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "alpha")

        # Test 'in' filter
        resp = self.test_client.get(
            '/test-items?filters=[{"field":"name","operator":"in","value":["alpha","beta"]}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 2)

        # Test 'or' conditional filter
        resp = self.test_client.get(
            '/test-items?filters=[{"operator":"or","value":[{"field":"name","operator":"eq","value":"alpha"},{"field":"name","operator":"eq","value":"charlie"}]}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 2)
        self.assertIn(data[0]["name"], ["alpha", "charlie"])
        self.assertIn(data[1]["name"], ["alpha", "charlie"])

        # Test 'null' operator
        resp = self.test_client.get(
            '/test-items?filters=[{"field":"value","operator":"null"}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "charlie")
        self.assertIsNone(data[0]["value"])

        # Test 'nnull' operator
        resp = self.test_client.get(
            '/test-items?filters=[{"field":"value","operator":"nnull"}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 2)

        # Test filtering with camelCase field name
        resp = self.test_client.get(
            '/test-items?filters=[{"field":"value","operator":"eq","value":20}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "beta")

        # Test filtering with camelCase field name
        created_item_time = data[0]["createdAt"]
        resp = self.test_client.get(
            f'/test-items?filters=[{{"field":"createdAt","operator":"eq","value":"{created_item_time}"}}]',
            headers=auth_header,
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        assert data is not None
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["createdAt"], created_item_time)


class TestCreateRepositoryDependencyFromFactory(unittest.TestCase):
    """Test class for _create_repository_dependency_from_factory method"""

    db_path: str

    def setUp(self):
        """Set up a new DB and FastAPI app for each test."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as temp_db:
            self.db_path = temp_db.name

        self.addCleanup(Path(self.db_path).unlink, missing_ok=True)

        self.engine = create_engine(
            f"sqlite:///{self.db_path}", connect_args={"check_same_thread": False}
        )

        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)

        self.repository_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=self.SessionLocal
        )
        self.user_info_provider = MockUserInfoProvider()

    def tearDown(self):
        """Drop all tables and dispose engine after each test."""
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_create_repository_dependency_from_factory(self):
        """Test that _create_repository_dependency_from_factory creates a working dependency."""
        # Create router
        crud_router = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.SessionLocal,
            repository_factory=self.repository_factory,
            user_info_provider=self.user_info_provider,
            jwt_secret_key=SECRET,
            resource_name="test-items",
            tags=["TestItems"],
        )

        # Create a secondary repository factory (simulating StudioRepositoryFactory)
        secondary_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=self.SessionLocal
        )

        # Use _create_repository_dependency_from_factory to create dependency
        secondary_dep = crud_router._create_repository_dependency_from_factory(
            secondary_factory
        )

        # Verify the dependency is callable
        self.assertTrue(callable(secondary_dep))

    def test_repository_dependency_shares_db_session(self):
        """Test that repositories created from dependency share the same DB session."""

        # Create a custom router subclass that exposes the dependency for testing
        class TestableRouter(
            BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository]
        ):
            def __init__(self, *args, secondary_factory, **kwargs):
                super().__init__(*args, **kwargs)
                self.get_secondary_repository_dep = (
                    self._create_repository_dependency_from_factory(secondary_factory)
                )
                self._register_test_route()

            def _register_test_route(self):
                @self.router.get("/test-session-sharing")
                async def test_session_sharing(
                    primary_repo: TestRepository = Depends(self.get_repository_dep),
                    secondary_repo: TestRepository = Depends(
                        self.get_secondary_repository_dep
                    ),
                ):
                    # Both repositories should have the same db session
                    return {
                        "primary_session_id": id(primary_repo.db),
                        "secondary_session_id": id(secondary_repo.db),
                        "same_session": primary_repo.db is secondary_repo.db,
                    }

        secondary_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=self.SessionLocal
        )

        router = TestableRouter(
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.SessionLocal,
            repository_factory=self.repository_factory,
            user_info_provider=self.user_info_provider,
            jwt_secret_key=SECRET,
            resource_name="test-items",
            tags=["TestItems"],
            secondary_factory=secondary_factory,
        ).get_router()

        app = FastAPI()
        app.include_router(router)
        test_client = TestClient(app)

        # Call the test endpoint
        resp = test_client.get("/test-session-sharing")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()

        # Verify both repositories share the same DB session
        self.assertTrue(data["same_session"])
        self.assertEqual(data["primary_session_id"], data["secondary_session_id"])


class TestStartupValidation(unittest.TestCase):
    """Test class for BaseCrudRouter startup validation"""

    db_path: str

    def setUp(self):
        """Set up a new DB for each test."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as temp_db:
            self.db_path = temp_db.name

        self.addCleanup(Path(self.db_path).unlink, missing_ok=True)

        self.engine = create_engine(
            f"sqlite:///{self.db_path}", connect_args={"check_same_thread": False}
        )

        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)

        self.repository_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=self.SessionLocal
        )
        self.user_info_provider = MockUserInfoProvider()

    def tearDown(self):
        """Drop all tables and dispose engine after each test."""
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_jwt_without_user_info_provider_raises_error(self):
        """Test that providing jwt_secret_key without user_info_provider raises ValueError."""
        with self.assertRaises(ValueError) as context:
            BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
                model_class=TestModel,
                create_schema=TestCreate,
                update_schema=TestUpdate,
                db_session_factory=self.SessionLocal,
                repository_factory=self.repository_factory,
                user_info_provider=None,  # No user_info_provider
                jwt_secret_key=SECRET,  # But JWT is enabled
                resource_name="test-items",
                tags=["TestItems"],
            )

        self.assertIn(
            "user_info_provider is required when jwt_secret_key is provided",
            str(context.exception),
        )

    def test_no_jwt_without_user_info_provider_succeeds(self):
        """Test that omitting both jwt_secret_key and user_info_provider is allowed."""
        # This should NOT raise an error
        router = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.SessionLocal,
            repository_factory=self.repository_factory,
            user_info_provider=None,
            jwt_secret_key=None,
            resource_name="test-items",
            tags=["TestItems"],
        )

        self.assertIsNotNone(router)
        self.assertIsNone(router.user_info_provider)
        self.assertIsNone(router.jwt_secret_key)

    def test_jwt_with_user_info_provider_succeeds(self):
        """Test that providing both jwt_secret_key and user_info_provider succeeds."""
        # This should NOT raise an error
        router = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.SessionLocal,
            repository_factory=self.repository_factory,
            user_info_provider=self.user_info_provider,
            jwt_secret_key=SECRET,
            resource_name="test-items",
            tags=["TestItems"],
        )

        self.assertIsNotNone(router)
        self.assertEqual(router.user_info_provider, self.user_info_provider)
        self.assertEqual(router.jwt_secret_key, SECRET)


REST_AUDIENCE = "https://api.example.test"
OTHER_AUDIENCE = "https://other.example.test"


def make_claims(**overrides: Any) -> dict[str, Any]:
    """Claims of a valid token for a known admin user, with overrides applied."""
    claims: dict[str, Any] = {"sub": "admin_user", "exp": int(time.time()) + 600}
    claims.update(overrides)
    return claims


def encode_claims(claims: dict[str, Any]) -> str:
    """Sign claims the same way the token issuers do (HS256)."""
    return jwt.encode(claims, SECRET, algorithm="HS256")


def make_login_claims(kind: str, **overrides: Any) -> dict[str, Any]:
    """Claims of a flask-jwt-extended 4.6.0 token as that library writes them.

    It always keeps the token kind (``access`` or ``refresh``) in a claim named
    ``type`` and writes no ``token_type`` and no ``aud`` unless it is configured
    to. The eight keys below are the whole claim set the library writes by default.
    """
    now = int(time.time())
    claims: dict[str, Any] = {
        "csrf": str(uuid.uuid4()),
        "exp": now + 600,
        "fresh": False,
        "iat": now,
        "jti": str(uuid.uuid4()),
        "nbf": now,
        "sub": "admin_user",
        "type": kind,
    }
    claims.update(overrides)
    return claims


def make_auth_server_claims(token_type: str, **overrides: Any) -> dict[str, Any]:
    """Claims of an OAuth authorization server token that names its audience.

    It keeps the token kind in ``token_type`` and writes no ``type``.
    """
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": "admin_user",
        "iss": "https://auth.example.test",
        "aud": REST_AUDIENCE,
        "iat": now,
        "exp": now + 600,
        "jti": str(uuid.uuid4()),
        "client_id": "some-client",
        "scopes": ["read", "write"],
        "token_type": token_type,
    }
    claims.update(overrides)
    return claims


class JwtValidationTestCase(unittest.TestCase):
    """Base for tests that probe BaseCrudRouter's token validation with claims."""

    def setUp(self):
        """Set up an in-memory DB shared by every connection of the test."""
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.session_factory = sessionmaker(bind=self.engine)

    def build_router(self, **jwt_options: Any) -> BaseCrudRouter:
        """Build a router; jwt_options are passed through to BaseCrudRouter."""
        return BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            model_class=TestModel,
            create_schema=TestCreate,
            update_schema=TestUpdate,
            db_session_factory=self.session_factory,
            repository_factory=TestRepositoryFactory(
                repository_class=TestRepository,
                db_session_factory=self.session_factory,
            ),
            user_info_provider=MockUserInfoProvider(),
            jwt_secret_key=SECRET,
            resource_name="test-items",
            tags=["TestItems"],
            **jwt_options,
        )

    def build_client(self, **jwt_options: Any) -> TestClient:
        """Build an app that serves the router's admin-only list endpoint."""
        app = FastAPI()
        app.include_router(self.build_router(**jwt_options).get_router())
        return TestClient(app)

    def request_with_claims(self, client: TestClient, claims: dict[str, Any]) -> Any:
        """Call an authenticated endpoint with a token carrying the claims."""
        return client.get(
            "/test-items",
            headers={"Authorization": f"Bearer {encode_claims(claims)}"},
        )

    def assert_accepted(self, client: TestClient, claims: dict[str, Any]) -> None:
        """The token passes validation and the admin endpoint answers 200."""
        resp = self.request_with_claims(client, claims)
        self.assertEqual(resp.status_code, 200, f"claims={claims} body={resp.text}")

    def assert_rejected(self, client: TestClient, claims: dict[str, Any]) -> None:
        """The token fails validation with the standard 401 INVALID_TOKEN error."""
        resp = self.request_with_claims(client, claims)
        self.assertEqual(resp.status_code, 401, f"claims={claims} body={resp.text}")
        self.assertEqual(resp.json()["detail"]["code"], INVALID_TOKEN)
        self.assertEqual(resp.headers["WWW-Authenticate"], "Bearer")


class TestJwtValidationDefaults(JwtValidationTestCase):
    """With no JWT options passed, only signature, expiry and sub are checked.

    A token that carries aud is rejected by python-jose, and token_type is not
    read. These tests pin the behaviour existing consumers depend on.
    """

    def test_token_with_aud_claim_is_rejected(self):
        """python-jose rejects any aud when no audience is expected."""
        client = self.build_client()
        self.assert_rejected(client, make_claims(aud=REST_AUDIENCE))
        self.assert_rejected(client, make_claims(aud=[REST_AUDIENCE, OTHER_AUDIENCE]))

    def test_token_without_aud_claim_is_accepted(self):
        """Tokens without aud (for example app login tokens) are accepted."""
        self.assert_accepted(self.build_client(), make_claims())

    def test_token_type_claim_is_not_checked(self):
        """Without an accepted token type, token_type is ignored, whatever it says."""
        client = self.build_client()
        for token_type in ("access", "refresh", "anything", None):
            with self.subTest(token_type=token_type):
                self.assert_accepted(client, make_claims(token_type=token_type))

    def test_token_without_sub_is_rejected(self):
        """A validly signed token with no sub claim is an invalid token."""
        claims = make_claims()
        del claims["sub"]
        self.assert_rejected(self.build_client(), claims)

    def test_expired_token_is_rejected(self):
        """An expired token is an invalid token."""
        self.assert_rejected(
            self.build_client(), make_claims(exp=int(time.time()) - 60)
        )

    def test_token_signed_with_another_key_is_rejected(self):
        """A token signed with a different secret is an invalid token."""
        forged = jwt.encode(make_claims(), "another-secret", algorithm="HS256")
        resp = self.build_client().get(
            "/test-items", headers={"Authorization": f"Bearer {forged}"}
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["detail"]["code"], INVALID_TOKEN)


class TestJwtAudience(JwtValidationTestCase):
    """jwt_audience: the one audience this router accepts."""

    def setUp(self):
        super().setUp()
        self.client = self.build_client(jwt_audience=REST_AUDIENCE)

    def test_token_without_aud_is_accepted(self):
        """Tokens that carry no aud keep working, so issuers can migrate gradually."""
        self.assert_accepted(self.client, make_claims())

    def test_token_with_matching_aud_is_accepted(self):
        """A token addressed to this audience is accepted."""
        self.assert_accepted(self.client, make_claims(aud=REST_AUDIENCE))

    def test_token_with_aud_list_containing_audience_is_accepted(self):
        """aud may list several recipients; one of them being this audience is enough."""
        self.assert_accepted(
            self.client, make_claims(aud=[OTHER_AUDIENCE, REST_AUDIENCE])
        )

    def test_token_with_other_aud_is_rejected(self):
        """A token addressed to another audience is rejected."""
        self.assert_rejected(self.client, make_claims(aud=OTHER_AUDIENCE))

    def test_token_with_aud_list_without_audience_is_rejected(self):
        """A token whose aud list does not name this audience is rejected."""
        self.assert_rejected(self.client, make_claims(aud=[OTHER_AUDIENCE, "third"]))

    def test_malformed_aud_is_rejected(self):
        """An aud that is neither a string nor a list of strings is rejected."""
        self.assert_rejected(self.client, make_claims(aud=123))
        self.assert_rejected(self.client, make_claims(aud=[REST_AUDIENCE, 1]))

    def test_token_type_is_not_checked_without_accepted_token_type(self):
        """The audience option alone does not look at token_type."""
        self.assert_accepted(
            self.client, make_claims(aud=REST_AUDIENCE, token_type="refresh")
        )

    def test_token_without_sub_is_rejected(self):
        """Missing sub is still an invalid token when an audience is configured."""
        claims = make_claims(aud=REST_AUDIENCE)
        del claims["sub"]
        self.assert_rejected(self.client, claims)

    def test_expired_token_with_matching_aud_is_rejected(self):
        """The audience option does not relax the other checks."""
        self.assert_rejected(
            self.client, make_claims(aud=REST_AUDIENCE, exp=int(time.time()) - 60)
        )


class TestJwtAcceptedTokenType(JwtValidationTestCase):
    """jwt_accepted_token_type with the ``token_type`` claim.

    The ``type`` claim is covered by TestJwtAcceptedTokenTypeBothClaims.
    """

    def setUp(self):
        super().setUp()
        self.client = self.build_client(jwt_accepted_token_type="access")

    def test_access_token_is_accepted(self):
        """A token whose token_type equals the accepted value is accepted."""
        self.assert_accepted(self.client, make_claims(token_type="access"))

    def test_refresh_token_is_rejected(self):
        """A token whose token_type differs is rejected, even without aud."""
        self.assert_rejected(self.client, make_claims(token_type="refresh"))

    def test_token_without_token_type_is_accepted(self):
        """Tokens that carry no claim naming their kind are accepted."""
        self.assert_accepted(self.client, make_claims())

    def test_null_token_type_is_rejected(self):
        """A token_type that is present but null is present and not the accepted value."""
        self.assert_rejected(self.client, make_claims(token_type=None))

    def test_non_string_token_type_is_rejected(self):
        """A token_type that is not the accepted string is rejected, whatever its type."""
        for token_type in (["access"], 1, True, ""):
            with self.subTest(token_type=token_type):
                self.assert_rejected(self.client, make_claims(token_type=token_type))

    def test_token_type_comparison_is_exact(self):
        """The comparison is case-sensitive and does not trim."""
        for token_type in ("Access", "access ", "ACCESS"):
            with self.subTest(token_type=token_type):
                self.assert_rejected(self.client, make_claims(token_type=token_type))

    def test_aud_is_not_relaxed_by_accepted_token_type(self):
        """The token type option alone does not accept tokens that carry aud."""
        self.assert_rejected(
            self.client, make_claims(aud=REST_AUDIENCE, token_type="access")
        )

    def test_token_without_sub_is_rejected(self):
        """Missing sub is still an invalid token when a token type is configured."""
        claims = make_claims(token_type="access")
        del claims["sub"]
        self.assert_rejected(self.client, claims)


class TestJwtAudienceAndTokenType(JwtValidationTestCase):
    """Both options together: a router that only accepts access tokens for itself."""

    def setUp(self):
        super().setUp()
        self.client = self.build_client(
            jwt_audience=REST_AUDIENCE, jwt_accepted_token_type="access"
        )

    def test_login_token_without_aud_and_token_type_is_accepted(self):
        """Tokens that carry no aud and no claim naming their kind keep working."""
        self.assert_accepted(self.client, make_claims())

    def test_access_token_for_this_audience_is_accepted(self):
        """An access token addressed to this audience is accepted."""
        self.assert_accepted(
            self.client, make_claims(aud=REST_AUDIENCE, token_type="access")
        )

    def test_refresh_token_for_this_audience_is_rejected(self):
        """Only the token type check stops a refresh token addressed to this audience."""
        self.assert_rejected(
            self.client, make_claims(aud=REST_AUDIENCE, token_type="refresh")
        )

    def test_access_token_for_other_audience_is_rejected(self):
        """Only the audience check stops an access token addressed to another audience."""
        self.assert_rejected(
            self.client, make_claims(aud=OTHER_AUDIENCE, token_type="access")
        )

    def test_refresh_token_for_other_audience_is_rejected(self):
        """A refresh token addressed to another audience fails both checks."""
        self.assert_rejected(
            self.client, make_claims(aud=OTHER_AUDIENCE, token_type="refresh")
        )

    def test_token_without_sub_is_rejected(self):
        """Missing sub is still an invalid token when both options are configured."""
        claims = make_claims(aud=REST_AUDIENCE, token_type="access")
        del claims["sub"]
        self.assert_rejected(self.client, claims)


class TestJwtAcceptedTokenTypeBothClaims(JwtValidationTestCase):
    """jwt_accepted_token_type reads both ``type`` and ``token_type``.

    Every claim of the two that is present must equal the accepted value.
    A token that carries neither is accepted.
    """

    KIND_CLAIMS = ("type", "token_type")

    def setUp(self):
        super().setUp()
        self.client = self.build_client(jwt_accepted_token_type="access")

    def test_login_access_token_is_accepted(self):
        """A login token whose type is access passes."""
        self.assert_accepted(self.client, make_login_claims("access"))

    def test_login_refresh_token_is_rejected(self):
        """A login token whose type is refresh is rejected, though it has no aud."""
        self.assert_rejected(self.client, make_login_claims("refresh"))

    def test_each_claim_alone_must_equal_the_accepted_value(self):
        """Either claim names the kind on its own, and only the accepted value passes."""
        for claim in self.KIND_CLAIMS:
            with self.subTest(claim=claim, value="access"):
                self.assert_accepted(self.client, make_claims(**{claim: "access"}))
            with self.subTest(claim=claim, value="refresh"):
                self.assert_rejected(self.client, make_claims(**{claim: "refresh"}))

    def test_null_and_non_string_values_are_rejected_in_either_claim(self):
        """A claim that is present with null or a non-string value is rejected."""
        for claim in self.KIND_CLAIMS:
            for value in (None, 1, 0, True, False, ["access"], {"kind": "access"}, ""):
                with self.subTest(claim=claim, value=value):
                    self.assert_rejected(self.client, make_claims(**{claim: value}))

    def test_comparison_is_exact_in_either_claim(self):
        """The comparison is case-sensitive and does not trim, for both claims."""
        for claim in self.KIND_CLAIMS:
            for value in ("Access", "ACCESS", "access ", " access"):
                with self.subTest(claim=claim, value=value):
                    self.assert_rejected(self.client, make_claims(**{claim: value}))

    def test_both_claims_must_equal_the_accepted_value(self):
        """With both claims present, one that is not access is enough to reject."""
        self.assert_accepted(
            self.client, make_claims(type="access", token_type="access")
        )
        self.assert_rejected(
            self.client, make_claims(type="access", token_type="refresh")
        )
        self.assert_rejected(
            self.client, make_claims(type="refresh", token_type="access")
        )
        self.assert_rejected(
            self.client, make_claims(type="refresh", token_type="refresh")
        )

    def test_a_valid_claim_does_not_excuse_a_null_or_non_string_one(self):
        """The other claim being access does not rescue a null or non-string claim."""
        for value in (None, 1, ["access"]):
            with self.subTest(value=value):
                self.assert_rejected(
                    self.client, make_claims(type="access", token_type=value)
                )
                self.assert_rejected(
                    self.client, make_claims(type=value, token_type="access")
                )

    def test_token_without_either_claim_is_accepted(self):
        """A token that names no kind at all passes."""
        self.assert_accepted(self.client, make_claims())

    def test_other_claim_names_are_not_read(self):
        """Only these two claim names say what a token is; others are ignored."""
        for claim in ("token_kind", "typ", "kind", "Type"):
            with self.subTest(claim=claim):
                self.assert_accepted(self.client, make_claims(**{claim: "refresh"}))

    def test_the_accepted_value_is_whatever_the_option_says(self):
        """The option is not tied to access: a router may accept only refresh."""
        client = self.build_client(jwt_accepted_token_type="refresh")
        self.assert_accepted(client, make_login_claims("refresh"))
        self.assert_rejected(client, make_login_claims("access"))
        self.assert_rejected(client, make_claims(token_type="access"))

    def test_login_tokens_follow_the_audience_option_too(self):
        """With both options, a login token is also held to the audience when it has one."""
        client = self.build_client(
            jwt_audience=REST_AUDIENCE, jwt_accepted_token_type="access"
        )
        self.assert_accepted(client, make_login_claims("access"))
        self.assert_accepted(client, make_login_claims("access", aud=REST_AUDIENCE))
        self.assert_rejected(client, make_login_claims("refresh"))
        self.assert_rejected(client, make_login_claims("refresh", aud=REST_AUDIENCE))
        self.assert_rejected(client, make_login_claims("access", aud=OTHER_AUDIENCE))

    def test_token_without_sub_is_rejected(self):
        """Missing sub is still an invalid token for a login-shaped access token."""
        claims = make_login_claims("access")
        del claims["sub"]
        self.assert_rejected(self.client, claims)


class TestJwtLoginTokensWithoutTokenTypeOption(JwtValidationTestCase):
    """Login-shaped tokens keep their kind in ``type``, which only an accepted
    token type makes the router read.
    """

    def test_login_tokens_are_accepted_without_options(self):
        """With no options, access and refresh login tokens both pass."""
        client = self.build_client()
        self.assert_accepted(client, make_login_claims("access"))
        self.assert_accepted(client, make_login_claims("refresh"))

    def test_login_tokens_are_accepted_with_audience_only(self):
        """An audience does not make the router look at the type claim."""
        client = self.build_client(jwt_audience=REST_AUDIENCE)
        self.assert_accepted(client, make_login_claims("access"))
        self.assert_accepted(client, make_login_claims("refresh"))

    def test_type_claim_is_not_read_without_accepted_token_type(self):
        """Whatever the type claim holds, it is ignored while the option is unset."""
        client = self.build_client(jwt_audience=REST_AUDIENCE)
        for kind in ("access", "refresh", "anything", None, 1, ["access"]):
            with self.subTest(type=kind):
                self.assert_accepted(client, make_login_claims("access", type=kind))


class TestJwtAuthServerShapedTokens(JwtValidationTestCase):
    """Tokens from an authorization server that names the audience and keeps the
    kind in ``token_type``.
    """

    def setUp(self):
        super().setUp()
        self.client = self.build_client(
            jwt_audience=REST_AUDIENCE, jwt_accepted_token_type="access"
        )

    def test_access_token_for_this_audience_is_accepted(self):
        """The full claim set of an access token for this router passes."""
        self.assert_accepted(self.client, make_auth_server_claims("access"))

    def test_refresh_token_for_this_audience_is_rejected(self):
        """A refresh token for this router is rejected."""
        self.assert_rejected(self.client, make_auth_server_claims("refresh"))

    def test_access_token_for_other_audience_is_rejected(self):
        """An access token for another audience is rejected."""
        self.assert_rejected(
            self.client, make_auth_server_claims("access", aud=OTHER_AUDIENCE)
        )

    def test_token_type_applies_without_aud(self):
        """The token type check does not depend on the token naming an audience."""
        for token_type, accepted in (("access", True), ("refresh", False)):
            claims = make_auth_server_claims(token_type)
            del claims["aud"]
            with self.subTest(token_type=token_type):
                if accepted:
                    self.assert_accepted(self.client, claims)
                else:
                    self.assert_rejected(self.client, claims)

    def test_tokens_with_aud_are_rejected_without_options(self):
        """With no options, python-jose rejects the token because it carries aud."""
        client = self.build_client()
        self.assert_rejected(client, make_auth_server_claims("access"))
        self.assert_rejected(client, make_auth_server_claims("refresh"))


class TestJwtOptionStartupValidation(JwtValidationTestCase):
    """The JWT options are checked when the router is built."""

    def test_options_default_to_none(self):
        """Not passing the options leaves both unset."""
        router = self.build_router()
        self.assertIsNone(router.jwt_audience)
        self.assertIsNone(router.jwt_accepted_token_type)

    def test_options_are_stored(self):
        """The configured options are readable on the router."""
        router = self.build_router(
            jwt_audience=REST_AUDIENCE, jwt_accepted_token_type="access"
        )
        self.assertEqual(router.jwt_audience, REST_AUDIENCE)
        self.assertEqual(router.jwt_accepted_token_type, "access")

    def test_empty_audience_raises_error(self):
        """An empty audience (for example an unset setting) is refused at startup."""
        with self.assertRaises(ValueError) as context:
            self.build_router(jwt_audience="")
        self.assertIn("jwt_audience", str(context.exception))

    def test_non_string_audience_raises_error(self):
        """python-jose accepts one audience; a list would make every request fail."""
        with self.assertRaises(ValueError) as context:
            self.build_router(jwt_audience=[REST_AUDIENCE])
        self.assertIn("jwt_audience", str(context.exception))

    def test_empty_accepted_token_type_raises_error(self):
        """An empty token type (for example an unset setting) is refused at startup."""
        with self.assertRaises(ValueError) as context:
            self.build_router(jwt_accepted_token_type="")
        self.assertIn("jwt_accepted_token_type", str(context.exception))

    def test_non_string_accepted_token_type_raises_error(self):
        """A list of token types is refused at startup, not turned into a rule."""
        with self.assertRaises(ValueError) as context:
            self.build_router(jwt_accepted_token_type=["access", "refresh"])
        self.assertIn("jwt_accepted_token_type", str(context.exception))

    def positional_arguments(self) -> list[Any]:
        """The ten positional arguments existing callers may already pass."""
        return [
            TestModel,
            TestCreate,
            TestUpdate,
            self.session_factory,
            MockUserInfoProvider(),
            SECRET,
            "test-items",
            ["TestItems"],
            TestRepositoryFactory(
                repository_class=TestRepository,
                db_session_factory=self.session_factory,
            ),
            None,  # manager_factory
        ]

    def test_existing_positional_call_still_works(self):
        """Callers that pass every existing parameter positionally are unaffected."""
        router = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository](
            *self.positional_arguments()
        )
        self.assertIsNone(router.jwt_audience)
        self.assertIsNone(router.jwt_accepted_token_type)

    def test_options_are_keyword_only_and_default_to_none(self):
        """The options cannot take the place of a positional argument."""
        parameters = inspect.signature(BaseCrudRouter.__init__).parameters
        for name in ("jwt_audience", "jwt_accepted_token_type"):
            with self.subTest(option=name):
                self.assertEqual(parameters[name].kind, inspect.Parameter.KEYWORD_ONLY)
                self.assertIsNone(parameters[name].default)
        self.assertEqual(
            parameters["manager_factory"].kind,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )


class ListQueryAllowListTestCase(JwtValidationTestCase):
    """Base for tests that send filters and sorting to the list endpoint."""

    def setUp(self):
        super().setUp()
        self.headers = {"Authorization": f"Bearer {make_jwt()}"}

    def seed(self, client: TestClient) -> None:
        """Create three items whose ``value`` differs."""
        for name, value in (("alpha", 10), ("beta", 20), ("charlie", 30)):
            resp = client.post(
                "/test-items",
                json={"name": name, "value": value},
                headers=self.headers,
            )
            self.assertEqual(resp.status_code, 201, resp.text)

    def list_items(self, client: TestClient, **params: Any) -> Any:
        """Call the list endpoint; ``filters`` and ``sort`` are JSON-encoded."""
        query = {key: json.dumps(value) for key, value in params.items()}
        return client.get("/test-items", params=query, headers=self.headers)

    def assert_refused(self, resp: Any, *mentions: str) -> None:
        """The query is refused with the standard 400 INVALID_QUERY_PARAMS error."""
        self.assertEqual(resp.status_code, 400, resp.text)
        detail = resp.json()["detail"]
        self.assertEqual(detail["code"], INVALID_QUERY_PARAMS)
        for text in mentions:
            self.assertIn(text, detail["detail"])


class TestListQueryAllowListDefaults(ListQueryAllowListTestCase):
    """With no allow list passed, the list endpoint takes any field, as before."""

    def test_any_field_can_be_filtered_and_sorted(self):
        """Not passing the options leaves filtering and sorting unrestricted."""
        client = self.build_client()
        self.seed(client)

        resp = self.list_items(
            client,
            filters=[{"field": "value", "operator": "eq", "value": 20}],
            sort=[["value", "desc"]],
        )

        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual([item["name"] for item in resp.json()["data"]], ["beta"])

    def test_options_default_to_none(self):
        """Not passing the options leaves both unset."""
        router = self.build_router()
        self.assertIsNone(router.filterable_fields)
        self.assertIsNone(router.sortable_fields)


class TestFilterableFields(ListQueryAllowListTestCase):
    """``filterable_fields`` names the only fields a client may filter by."""

    def setUp(self):
        super().setUp()
        self.client = self.build_client(filterable_fields=["name", "created_at"])
        self.seed(self.client)

    def test_listed_field_is_filtered(self):
        """A filter on a listed field works as before."""
        resp = self.list_items(
            self.client, filters=[{"field": "name", "operator": "eq", "value": "beta"}]
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual([item["name"] for item in resp.json()["data"]], ["beta"])

    def test_unlisted_field_is_refused(self):
        """A filter on any other field is refused before the repository runs."""
        resp = self.list_items(
            self.client, filters=[{"field": "value", "operator": "eq", "value": 20}]
        )
        self.assert_refused(resp, "value")

    def test_unknown_field_is_refused_like_an_unlisted_one(self):
        """The answer does not tell an existing column from a missing one."""
        resp = self.list_items(
            self.client, filters=[{"field": "no_such", "operator": "eq", "value": 1}]
        )
        self.assert_refused(resp, "no_such")

    def test_camel_case_field_is_matched_after_conversion(self):
        """The allow list is written in snake_case; clients send camelCase."""
        resp = self.list_items(
            self.client, filters=[{"field": "createdAt", "operator": "nnull"}]
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["total"], 3)

    def test_unlisted_field_inside_groups_is_refused(self):
        """An ``or``/``and`` group cannot carry an unlisted field, however deep."""
        unlisted = {"field": "value", "operator": "eq", "value": 20}
        listed = {"field": "name", "operator": "eq", "value": "alpha"}
        for filters in (
            [{"operator": "or", "value": [listed, unlisted]}],
            [{"operator": "and", "value": [{"operator": "or", "value": [unlisted]}]}],
        ):
            with self.subTest(filters=filters):
                self.assert_refused(
                    self.list_items(self.client, filters=filters), "value"
                )

    def test_listed_fields_inside_a_group_are_filtered(self):
        """A group made of listed fields works as before."""
        resp = self.list_items(
            self.client,
            filters=[
                {
                    "operator": "or",
                    "value": [
                        {"field": "name", "operator": "eq", "value": "alpha"},
                        {"field": "name", "operator": "eq", "value": "charlie"},
                    ],
                }
            ],
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["total"], 2)

    def test_malformed_filter_is_refused(self):
        """What is neither a field condition nor a group cannot pass unchecked."""
        for filters in (
            ["name"],
            [{"value": "x"}],
            [{"field": 1, "operator": "eq", "value": 1}],
            [{"operator": "or", "value": {"field": "value", "operator": "null"}}],
            [{"operator": "or"}],
        ):
            with self.subTest(filters=filters):
                self.assert_refused(self.list_items(self.client, filters=filters))

    def test_sorting_is_not_restricted_by_filterable_fields(self):
        """Each option restricts its own query key only."""
        resp = self.list_items(self.client, sort=[["value", "desc"]])
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["data"][0]["name"], "charlie")

    def test_no_filter_and_empty_filter_are_accepted(self):
        """The allow list only looks at fields a client names."""
        self.assertEqual(self.list_items(self.client).status_code, 200)
        self.assertEqual(self.list_items(self.client, filters=[]).status_code, 200)


class TestSortableFields(ListQueryAllowListTestCase):
    """``sortable_fields`` names the only fields a client may sort by."""

    def setUp(self):
        super().setUp()
        self.client = self.build_client(sortable_fields=["created_at", "name"])
        self.seed(self.client)

    def test_listed_field_is_sorted(self):
        """Sorting by a listed field works as before, camelCase included."""
        resp = self.list_items(self.client, sort=[["name", "desc"]])
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["data"][0]["name"], "charlie")
        resp = self.list_items(self.client, sort=[["createdAt", "asc"]])
        self.assertEqual(resp.status_code, 200, resp.text)

    def test_unlisted_field_is_refused(self):
        """One unlisted field refuses the whole sort."""
        resp = self.list_items(self.client, sort=[["name", "asc"], ["value", "desc"]])
        self.assert_refused(resp, "value")

    def test_filtering_is_not_restricted_by_sortable_fields(self):
        """Each option restricts its own query key only."""
        resp = self.list_items(
            self.client, filters=[{"field": "value", "operator": "eq", "value": 20}]
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["total"], 1)


class TestEmptyAllowLists(ListQueryAllowListTestCase):
    """An empty allow list allows no field; it is not the same as no allow list."""

    def setUp(self):
        super().setUp()
        self.client = self.build_client(filterable_fields=[], sortable_fields=[])
        self.seed(self.client)

    def test_every_field_is_refused(self):
        """Any filter and any sort is refused."""
        self.assert_refused(
            self.list_items(self.client, filters=[{"field": "id", "operator": "null"}])
        )
        self.assert_refused(self.list_items(self.client, sort=[["id", "asc"]]))

    def test_plain_listing_still_works(self):
        """A request that names no field is served."""
        resp = self.list_items(self.client)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["total"], 3)


class TestAllowListStartupValidation(ListQueryAllowListTestCase):
    """The allow lists are checked when the router is built."""

    def test_options_are_stored_as_sets(self):
        """The configured fields are readable on the router."""
        router = self.build_router(
            filterable_fields=["name", "name"], sortable_fields=("created_at",)
        )
        self.assertEqual(router.filterable_fields, frozenset({"name"}))
        self.assertEqual(router.sortable_fields, frozenset({"created_at"}))

    def test_bare_string_raises_error(self):
        """A string would be read as a list of its characters."""
        for option in ("filterable_fields", "sortable_fields"):
            with self.subTest(option=option):
                with self.assertRaises(ValueError) as context:
                    self.build_router(**{option: "name"})
                self.assertIn(option, str(context.exception))

    def test_non_string_or_empty_field_raises_error(self):
        """Every entry is a non-empty field name."""
        for fields in ([1], [""], [None], ["name", ""]):
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError) as context:
                    self.build_router(filterable_fields=fields)
                self.assertIn("filterable_fields", str(context.exception))

    def test_camel_case_field_raises_error(self):
        """Fields are compared in snake_case, so a camelCase entry never matches."""
        with self.assertRaises(ValueError) as context:
            self.build_router(sortable_fields=["createdAt"])
        self.assertIn("created_at", str(context.exception))

    def test_options_are_keyword_only_and_default_to_none(self):
        """The options cannot take the place of a positional argument."""
        parameters = inspect.signature(BaseCrudRouter.__init__).parameters
        for name in ("filterable_fields", "sortable_fields"):
            with self.subTest(option=name):
                self.assertEqual(parameters[name].kind, inspect.Parameter.KEYWORD_ONLY)
                self.assertIsNone(parameters[name].default)


class TestAllowListInCustomListRoute(ListQueryAllowListTestCase):
    """A subclass that parses the query itself gets the same check."""

    def test_parse_query_params_refuses_unlisted_fields(self):
        """``_parse_query_params`` is where a custom list route meets the check."""
        router = self.build_router(filterable_fields=["name"], sortable_fields=["name"])

        sort, filters = router._parse_query_params(
            '[["name","asc"]]', '[{"field":"name","operator":"null"}]'
        )
        self.assertEqual(sort, [("name", "asc")])
        self.assertEqual(filters, [{"field": "name", "operator": "null"}])

        for sort_param, filters_param in (
            ('[["value","asc"]]', None),
            (None, '[{"field":"value","operator":"null"}]'),
        ):
            with self.subTest(sort=sort_param, filters=filters_param):
                with self.assertRaises(HTTPException) as context:
                    router._parse_query_params(sort_param, filters_param)
                self.assertEqual(context.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
