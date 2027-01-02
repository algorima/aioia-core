import unittest
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jose import jwt

from aioia_core.errors import INVALID_TOKEN
from aioia_core.fastapi import create_token_user_id_dependency

SECRET = "test-secret-key"


def make_token(secret: str = SECRET, **claims: Any) -> str:
    payload = {
        "sub": "user-1",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        **claims,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def make_client(**options: Any) -> TestClient:
    get_user_id = create_token_user_id_dependency(SECRET, **options)
    app = FastAPI()

    @app.get("/me")
    def me(user_id: str | None = Depends(get_user_id)):
        return {"userId": user_id}

    return TestClient(app)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestTokenUserIdDependency(unittest.TestCase):
    def assert_rejected(self, client: TestClient, token: str):
        response = client.get("/me", headers=bearer(token))

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], INVALID_TOKEN)
        self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_returns_the_subject_of_a_valid_token(self):
        response = make_client().get("/me", headers=bearer(make_token()))

        self.assertEqual(response.json(), {"userId": "user-1"})

    def test_returns_none_without_a_token(self):
        response = make_client().get("/me")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"userId": None})

    def test_rejects_a_token_signed_with_another_secret(self):
        self.assert_rejected(make_client(), make_token("another-secret"))

    def test_rejects_an_expired_token(self):
        expired = datetime.now(timezone.utc) - timedelta(minutes=1)

        self.assert_rejected(make_client(), make_token(exp=expired))

    def test_rejects_a_token_without_a_subject(self):
        token = jwt.encode({"name": "x"}, SECRET, algorithm="HS256")

        self.assert_rejected(make_client(), token)

    def test_rejects_another_audience(self):
        client = make_client(jwt_audience="api")

        self.assert_rejected(client, make_token(aud="other"))

    def test_rejects_another_token_type(self):
        client = make_client(jwt_accepted_token_type="access")

        self.assert_rejected(client, make_token(type="refresh"))

    def test_rejects_an_unset_secret_or_option_when_created(self):
        with self.assertRaises(ValueError):
            create_token_user_id_dependency("")
        with self.assertRaises(ValueError):
            create_token_user_id_dependency(SECRET, jwt_audience="")
        with self.assertRaises(ValueError):
            create_token_user_id_dependency(SECRET, jwt_accepted_token_type="")
