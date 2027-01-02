import unittest
from unittest.mock import MagicMock

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from aioia_core.fastapi import create_db_session_dependency


class TestDbSessionDependency(unittest.TestCase):
    def setUp(self):
        self.session_factory = MagicMock(side_effect=lambda: MagicMock(spec=Session))
        self.get_db = create_db_session_dependency(self.session_factory)
        self.seen: list[Session] = []

        def other_dependency(db: Session = Depends(self.get_db)) -> None:
            self.seen.append(db)

        app = FastAPI()

        @app.get("/probe")
        def probe(
            _other: None = Depends(other_dependency),
            db: Session = Depends(self.get_db),
        ):
            self.seen.append(db)
            db.close.assert_not_called()  # type: ignore[attr-defined]
            return {}

        self.client = TestClient(app)

    def test_one_request_gets_one_session_and_closes_it(self):
        self.assertEqual(self.client.get("/probe").status_code, 200)

        self.assertEqual(self.session_factory.call_count, 1)
        self.assertIs(self.seen[0], self.seen[1])
        self.seen[0].close.assert_called_once_with()  # type: ignore[attr-defined]

    def test_each_request_gets_its_own_session(self):
        self.client.get("/probe")
        self.client.get("/probe")

        self.assertEqual(self.session_factory.call_count, 2)
        self.assertIsNot(self.seen[0], self.seen[2])
