from __future__ import annotations

import unittest
from collections.abc import Iterator
from typing import NewType

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import String, create_engine, select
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


class DBMemoOwner(Base):
    """An owner row that is created the first time a caller saves something."""

    __tablename__ = "test_owned_router_owners"

    id: Mapped[str] = mapped_column(String, primary_key=True)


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

        def get_db() -> Iterator[Session]:
            with session_factory() as db:
                yield db

        router = BaseOwnedCrudRouter[
            Memo, MemoCreate, MemoUpdate, MemoRepository, OwnerId
        ](
            model_class=Memo,
            create_schema=MemoCreate,
            update_schema=MemoUpdate,
            db_dependency=get_db,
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


class TestCallerWithoutAnOwnerYet(unittest.TestCase):
    """Saving creates the caller's owner row; reading must not."""

    def setUp(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.session_factory = sessionmaker(bind=engine)
        self.owner_sessions: list[Session] = []
        self.repository_sessions: list[Session] = []

        def get_db() -> Iterator[Session]:
            with self.session_factory() as db:
                yield db

        def ensure_owner(
            x_owner: str = Header(), db: Session = Depends(get_db)
        ) -> OwnerId:
            self.owner_sessions.append(db)
            if db.get(DBMemoOwner, x_owner) is None:
                db.add(DBMemoOwner(id=x_owner))
                db.flush()
            return OwnerId(x_owner)

        def find_owner(
            x_owner: str = Header(), db: Session = Depends(get_db)
        ) -> OwnerId | None:
            return OwnerId(x_owner) if db.get(DBMemoOwner, x_owner) else None

        def repository_of(db: Session) -> MemoRepository:
            self.repository_sessions.append(db)
            return MemoRepository(db)

        router = BaseOwnedCrudRouter[
            Memo, MemoCreate, MemoUpdate, MemoRepository, OwnerId
        ](
            model_class=Memo,
            create_schema=MemoCreate,
            update_schema=MemoUpdate,
            db_dependency=get_db,
            repository_factory=BaseOwnedRepositoryFactory(
                repository_class=repository_of
            ),
            owner_dependency=ensure_owner,
            find_owner_dependency=find_owner,
            resource_name="memos",
            tags=["Memos"],
        )
        app = FastAPI()
        app.include_router(router.get_router())
        self.client = TestClient(app)

        created = self.client.post("/memos", json={"title": "alice's"}, headers=ALICE)
        self.alice_memo_id = created.json()["data"]["id"]

    def _owners(self) -> list[str]:
        with self.session_factory() as db:
            return sorted(db.scalars(select(DBMemoOwner.id)))

    def test_reading_routes_find_nothing_and_create_no_owner(self) -> None:
        memo = f"/memos/{self.alice_memo_id}"

        listed = self.client.get("/memos", headers=BOB)
        responses = [
            self.client.get(memo, headers=BOB),
            self.client.patch(memo, json={"title": "stolen"}, headers=BOB),
            self.client.delete(memo, headers=BOB),
        ]

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json(), {"data": [], "total": 0})
        self.assertEqual([r.status_code for r in responses], [404] * 3)
        self.assertEqual(self._owners(), ["alice"])
        still = self.client.get(memo, headers=ALICE)
        self.assertEqual(still.json()["data"]["title"], "alice's")

    def test_create_stores_the_new_owner_with_the_item(self) -> None:
        created = self.client.post("/memos", json={"title": "bob's"}, headers=BOB)

        self.assertEqual(created.status_code, 201)
        self.assertEqual(self._owners(), ["alice", "bob"])
        self.assertEqual(self.client.get("/memos", headers=BOB).json()["total"], 1)

    def test_owner_dependency_and_repository_share_the_session(self) -> None:
        self.assertEqual(len(self.owner_sessions), 1)
        self.assertIs(self.owner_sessions[0], self.repository_sessions[0])
