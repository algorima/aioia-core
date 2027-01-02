"""Role and administrator dependencies used outside the CRUD router."""

import unittest
from collections.abc import Iterator
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from aioia_core.auth import UserInfo, UserRole
from aioia_core.errors import FORBIDDEN, INVALID_TOKEN
from aioia_core.fastapi import (
    create_admin_user_dependency,
    create_token_user_id_dependency,
    create_user_role_dependency,
)
from tests.unit.test_base_crud_router import SECRET, MockUserInfoProvider, make_jwt


class CountingUserInfoProvider(MockUserInfoProvider):
    def __init__(self) -> None:
        self.lookups = 0

    def get_user_info(self, user_id: str, db: Session) -> UserInfo | None:
        self.lookups += 1
        return super().get_user_info(user_id, db)


def get_db() -> Iterator[Session]:
    yield Session()


def auth(sub: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(sub)}"}


class TestRoleAndAdminDependencies(unittest.TestCase):
    def setUp(self):
        self.provider = CountingUserInfoProvider()
        get_user_id = create_token_user_id_dependency(SECRET)
        get_role = create_user_role_dependency(
            user_id_dependency=get_user_id,
            db_dependency=get_db,
            user_info_provider=self.provider,
        )
        require_admin = create_admin_user_dependency(
            user_id_dependency=get_user_id, user_role_dependency=get_role
        )
        app = FastAPI()

        @app.get("/role")
        def read_role(role: UserRole | None = Depends(get_role)) -> Any:
            return {"role": role}

        @app.get("/admin")
        def read_admin(
            user_id: str = Depends(require_admin),
            role: UserRole | None = Depends(get_role),
        ) -> Any:
            return {"userId": user_id, "role": role}

        self.client = TestClient(app)

    def test_role_of_the_request_user(self):
        cases: tuple[tuple[dict[str, str], str | None], ...] = (
            ({}, None),
            (auth("regular_user"), UserRole.USER.value),
            (auth("admin_user"), UserRole.ADMIN.value),
        )
        for headers, role in cases:
            with self.subTest(headers=headers):
                response = self.client.get("/role", headers=headers)
                self.assertEqual(response.json(), {"role": role})

    def test_unknown_user_is_unauthorized(self):
        response = self.client.get("/role", headers=auth("unknown_user"))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], INVALID_TOKEN)

    def test_only_an_administrator_passes(self):
        response = self.client.get("/admin", headers=auth("admin_user"))

        self.assertEqual(response.json()["userId"], "admin_user")
        for headers in ({}, auth("regular_user")):
            with self.subTest(headers=headers):
                rejected = self.client.get("/admin", headers=headers)
                self.assertEqual(rejected.status_code, 403)
                self.assertEqual(rejected.json()["detail"]["code"], FORBIDDEN)

    def test_one_request_looks_the_user_up_once(self):
        self.client.get("/admin", headers=auth("admin_user"))

        self.assertEqual(self.provider.lookups, 1)


if __name__ == "__main__":
    unittest.main()
