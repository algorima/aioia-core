from __future__ import annotations

import unittest
from typing import NewType

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import String, create_engine
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from aioia_core.errors import RESOURCE_NOT_FOUND
from aioia_core.factories import BaseOwnedRepositoryFactory
from aioia_core.fastapi import BaseOwnedCrudRouter
from aioia_core.models import Base
from aioia_core.models import BaseModel as DBBaseModel
from aioia_core.repositories import BaseOwnedRepository

OwnerId = NewType("OwnerId", str)


class Memo(BaseModel):
    id: str
    title: str


class MemoCreate(BaseModel):
    title: str


class MemoUpdate(BaseModel):
    title: str | None = None


class DBMemo(DBBaseModel):
    __tablename__ = "test_owned_router_memos"

    owner_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)


class MemoRepository(
    BaseOwnedRepository[Memo, DBMemo, MemoCreate, MemoUpdate, OwnerId]
):
    def __init__(self, db_session: Session):
        super().__init__(
            db_session=db_session,
            db_model=DBMemo,
            convert_to_model=lambda db: Memo(id=db.id, title=db.title),
            convert_to_db_model=lambda schema: schema.model_dump(),
            owner_field="owner_id",
        )


def owner_from_header(x_owner: str | None = Header(default=None)) -> OwnerId:
    """Stands in for the consumer's own cookie or token check."""
    if not x_owner:
        raise HTTPException(status_code=401, detail="owner required")
    return OwnerId(x_owner)


ALICE = {"X-Owner": "alice"}
BOB = {"X-Owner": "bob"}


class TestBaseOwnedCrudRouter(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine)

        router = BaseOwnedCrudRouter[
            Memo, MemoCreate, MemoUpdate, MemoRepository, OwnerId
        ](
            model_class=Memo,
            create_schema=MemoCreate,
            update_schema=MemoUpdate,
            db_session_factory=session_factory,
            repository_factory=BaseOwnedRepositoryFactory(
                repository_class=MemoRepository
            ),
            owner_dependency=owner_from_header,
            resource_name="memos",
            tags=["Memos"],
        )
        app = FastAPI()
        app.include_router(router.get_router())
        self.client = TestClient(app)

        created = self.client.post("/memos", json={"title": "alice's"}, headers=ALICE)
        self.assertEqual(created.status_code, 201)
        self.alice_memo_id = created.json()["data"]["id"]
        self.client.post("/memos", json={"title": "bob's"}, headers=BOB)

    def test_every_route_needs_an_owner(self) -> None:
        memo = f"/memos/{self.alice_memo_id}"
        responses = [
            self.client.get("/memos"),
            self.client.post("/memos", json={"title": "x"}),
            self.client.get(memo),
            self.client.patch(memo, json={"title": "x"}),
            self.client.delete(memo),
        ]

        self.assertEqual([r.status_code for r in responses], [401] * 5)

    def test_list_returns_only_the_callers_items(self) -> None:
        response = self.client.get("/memos", headers=ALICE)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual([m["title"] for m in body["data"]], ["alice's"])

    def test_list_paginates(self) -> None:
        self.client.post("/memos", json={"title": "second"}, headers=ALICE)

        response = self.client.get("/memos?current=2&pageSize=1", headers=ALICE)

        body = response.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["data"]), 1)

    def test_owner_reads_updates_and_deletes_their_item(self) -> None:
        memo = f"/memos/{self.alice_memo_id}"

        self.assertEqual(self.client.get(memo, headers=ALICE).status_code, 200)
        patched = self.client.patch(memo, json={"title": "renamed"}, headers=ALICE)
        self.assertEqual(patched.json()["data"]["title"], "renamed")
        deleted = self.client.delete(memo, headers=ALICE)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["data"]["id"], self.alice_memo_id)
        self.assertEqual(self.client.get(memo, headers=ALICE).status_code, 404)

    def test_another_owner_gets_the_same_404_as_a_missing_item(self) -> None:
        memo = f"/memos/{self.alice_memo_id}"
        missing = "/memos/does-not-exist"

        for path in (memo, missing):
            responses = [
                self.client.get(path, headers=BOB),
                self.client.patch(path, json={"title": "stolen"}, headers=BOB),
                self.client.delete(path, headers=BOB),
            ]
            for response in responses:
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()["detail"]["code"], RESOURCE_NOT_FOUND)

        still = self.client.get(memo, headers=ALICE)
        self.assertEqual(still.json()["data"]["title"], "alice's")
