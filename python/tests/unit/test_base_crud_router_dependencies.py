"""BaseCrudRouter built from the application's session and admin dependencies."""

import tempfile
import unittest
import warnings
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from aioia_core.errors import FORBIDDEN, INVALID_TOKEN
from aioia_core.fastapi import (
    BaseCrudRouter,
    create_admin_user_dependency,
    create_db_session_dependency,
    create_token_user_id_dependency,
    create_user_role_dependency,
)
from aioia_core.testing.crud_fixtures import (
    Base,
    TestCreate,
    TestModel,
    TestRepository,
    TestRepositoryFactory,
    TestUpdate,
)
from tests.unit.test_base_crud_router import SECRET, MockUserInfoProvider, make_jwt

TestRouter = BaseCrudRouter[TestModel, TestCreate, TestUpdate, TestRepository]

ROUTES: tuple[tuple[str, str, dict[str, Any]], ...] = (
    ("get", "/test-items", {}),
    ("post", "/test-items", {"json": {"name": "foo"}}),
    ("get", "/test-items/missing", {}),
    ("patch", "/test-items/missing", {"json": {"name": "bar"}}),
    ("delete", "/test-items/missing", {}),
)


def auth(sub: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(sub)}"}


class DependencyTestCase(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as temp_db:
            db_path = temp_db.name
        self.addCleanup(Path(db_path).unlink, missing_ok=True)
        engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)

        self.opened: list[Session] = []
        session_factory = sessionmaker(bind=engine)

        def open_session() -> Session:
            session = session_factory()
            self.opened.append(session)
            return session

        self.get_db = create_db_session_dependency(open_session)
        self.repository_factory = TestRepositoryFactory(
            repository_class=TestRepository, db_session_factory=session_factory
        )

    def build_router(self, **kwargs: Any) -> Any:
        arguments: dict[str, Any] = {
            "model_class": TestModel,
            "create_schema": TestCreate,
            "update_schema": TestUpdate,
            "db_dependency": self.get_db,
            "repository_factory": self.repository_factory,
            "resource_name": "test-items",
            "tags": ["TestItems"],
        }
        arguments.update(kwargs)
        return TestRouter(**arguments)

    def client(self, **kwargs: Any) -> TestClient:
        app = FastAPI()
        app.include_router(self.build_router(**kwargs).get_router())
        return TestClient(app)

    def require_admin(self):
        user_id = create_token_user_id_dependency(SECRET)
        return create_admin_user_dependency(
            user_id_dependency=user_id,
            user_role_dependency=create_user_role_dependency(
                user_id_dependency=user_id,
                db_dependency=self.get_db,
                user_info_provider=MockUserInfoProvider(),
            ),
        )


class TestWithoutAdminDependency(DependencyTestCase):
    def test_every_route_is_forbidden(self):
        client = self.client()
        for method, path, kwargs in ROUTES:
            for headers in ({}, auth("admin_user")):
                with self.subTest(method=method, path=path, headers=headers):
                    response = client.request(method, path, headers=headers, **kwargs)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(response.json()["detail"]["code"], FORBIDDEN)


class TestWithAdminDependency(DependencyTestCase):
    def test_admin_can_create_and_read(self):
        client = self.client(admin_dependency=self.require_admin())

        created = client.post(
            "/test-items", json={"name": "foo"}, headers=auth("admin_user")
        )
        self.assertEqual(created.status_code, 201)
        item_id = created.json()["data"]["id"]
        read = client.get(f"/test-items/{item_id}", headers=auth("admin_user"))

        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json()["data"]["name"], "foo")

    def test_others_are_rejected_on_every_route(self):
        client = self.client(admin_dependency=self.require_admin())
        cases: tuple[tuple[dict[str, str], int, str], ...] = (
            ({}, 403, FORBIDDEN),
            (auth("regular_user"), 403, FORBIDDEN),
            (auth("unknown_user"), 401, INVALID_TOKEN),
            ({"Authorization": "Bearer not-a-token"}, 401, INVALID_TOKEN),
        )
        for method, path, kwargs in ROUTES:
            for headers, status_code, code in cases:
                with self.subTest(method=method, path=path, headers=headers):
                    response = client.request(method, path, headers=headers, **kwargs)
                    self.assertEqual(response.status_code, status_code)
                    self.assertEqual(response.json()["detail"]["code"], code)

    def test_check_and_repository_share_the_request_session(self):
        client = self.client(admin_dependency=self.require_admin())

        client.get("/test-items", headers=auth("admin_user"))

        self.assertEqual(len(self.opened), 1)


class TestArguments(DependencyTestCase):
    def test_no_deprecation_warning(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.build_router()

        # FastAPI warns about the list route itself, so look for this one only
        self.assertEqual([w for w in caught if "db_dependency" in str(w.message)], [])

    def test_user_dependencies_are_not_provided(self):
        router = self.build_router()

        self.assertFalse(hasattr(router, "get_current_user_id_dep"))
        self.assertFalse(hasattr(router, "get_current_user_role_dep"))

    def test_arguments_of_the_two_forms_cannot_be_mixed(self):
        legacy = {
            "db_session_factory": sessionmaker(),
            "user_info_provider": MockUserInfoProvider(),
            "jwt_secret_key": SECRET,
            "jwt_audience": "aud",
            "jwt_accepted_token_type": "access",
            "manager_factory": self.repository_factory,
        }
        for name, value in legacy.items():
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, name):
                    self.build_router(**{name: value})

    def test_admin_dependency_needs_db_dependency(self):
        with self.assertRaisesRegex(ValueError, "admin_dependency"):
            self.build_router(
                db_dependency=None,
                db_session_factory=sessionmaker(),
                admin_dependency=self.require_admin(),
            )

    def test_a_session_source_is_required(self):
        with self.assertRaisesRegex(ValueError, "db_dependency"):
            self.build_router(db_dependency=None)

    def test_resource_name_and_tags_are_required(self):
        for name in ("resource_name", "tags"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(TypeError, name):
                    self.build_router(**{name: None})

    def test_legacy_arguments_warn(self):
        with self.assertWarnsRegex(DeprecationWarning, "db_dependency"):
            self.build_router(
                db_dependency=None,
                db_session_factory=sessionmaker(),
                user_info_provider=MockUserInfoProvider(),
                jwt_secret_key=SECRET,
            )


if __name__ == "__main__":
    unittest.main()
