from __future__ import annotations

import unittest
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from aioia_core.models import BaseModel as DBBaseModel
from aioia_core.repositories import BaseRepository, BaseSessionRepository
from aioia_core.testing import DatabaseTestCase
from aioia_core.types import UnitOfWork


class NoteModel(BaseModel):
    """테스트용 메모 모델"""

    id: str | None = None
    title: str
    content: str


class DBTestModel(DBBaseModel):
    """테스트용 SQLAlchemy 모델"""

    __tablename__ = "test_unit_of_work_models"

    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(String, nullable=False)


def convert_db_model_to_model(db_model: DBTestModel) -> NoteModel:
    """DB 모델을 Pydantic 모델로 변환"""
    return NoteModel(
        id=db_model.id,
        title=db_model.title,
        content=db_model.content,
    )


def convert_model_to_db_model(model: NoteModel) -> dict[str, Any]:
    """Pydantic 모델을 DB 모델 데이터로 변환"""
    return {"title": model.title, "content": model.content}


class _NoteRepository(BaseSessionRepository):
    """BaseRepository를 쓰지 않는 저장소가 BaseSessionRepository를 직접 상속하는 예"""

    def add_note(self, title: str) -> str:
        item = DBTestModel(id=str(uuid4()), title=title, content="본문")
        self.db_session.add(item)
        self._commit_or_flush()
        return item.id


class TestUnitOfWorkProtocol(DatabaseTestCase):
    """SQLAlchemy Session이 UnitOfWork 계약을 그대로 만족하는지"""

    def test_session_is_a_unit_of_work(self):
        unit_of_work: UnitOfWork = self.session
        repository = _NoteRepository(self.session, autocommit=False)

        note_id = repository.add_note("커밋할 메모")
        unit_of_work.commit()
        self.session.rollback()

        self.assertIsNotNone(self.session.get(DBTestModel, note_id))

    def test_rollback_discards_flushed_writes(self):
        unit_of_work: UnitOfWork = self.session
        repository = _NoteRepository(self.session, autocommit=False)

        note_id = repository.add_note("버릴 메모")
        unit_of_work.rollback()

        self.assertIsNone(self.session.get(DBTestModel, note_id))


class TestBaseSessionRepository(DatabaseTestCase):
    """BaseSessionRepository의 autocommit 동작"""

    def test_autocommit_defaults_to_true(self):
        repository = _NoteRepository(self.session)

        note_id = repository.add_note("바로 커밋")
        self.session.rollback()

        self.assertTrue(repository.autocommit)
        self.assertIsNotNone(self.session.get(DBTestModel, note_id))

    def test_autocommit_false_only_flushes(self):
        repository = _NoteRepository(self.session, autocommit=False)

        note_id = repository.add_note("flush만")

        self.assertIsNotNone(self.session.get(DBTestModel, note_id))
        self.session.rollback()
        self.assertIsNone(self.session.get(DBTestModel, note_id))


class TestBaseRepositoryAutocommit(DatabaseTestCase):
    """BaseRepository의 쓰기 메서드가 autocommit=False에서 커밋하지 않는지"""

    def _repository(
        self, session: Session, **kwargs: Any
    ) -> BaseRepository[NoteModel, DBTestModel, NoteModel, NoteModel]:
        return BaseRepository[NoteModel, DBTestModel, NoteModel, NoteModel](
            db_session=session,
            db_model=DBTestModel,
            convert_to_model=convert_db_model_to_model,
            convert_to_db_model=convert_model_to_db_model,
            **kwargs,
        )

    def test_create_without_autocommit_is_rolled_back(self):
        repository = self._repository(self.session, autocommit=False)

        created = repository.create(NoteModel(title="제목", content="내용"))
        assert created.id is not None

        self.session.rollback()
        self.assertIsNone(self.session.get(DBTestModel, created.id))

    def test_update_without_autocommit_is_rolled_back(self):
        created = self._repository(self.session).create(
            NoteModel(title="원래 제목", content="내용")
        )
        assert created.id is not None
        repository = self._repository(self.session, autocommit=False)

        updated = repository.update(
            created.id, NoteModel(title="바뀐 제목", content="내용")
        )
        assert updated is not None
        self.assertEqual(updated.title, "바뀐 제목")

        self.session.rollback()
        db_item = self.session.get(DBTestModel, created.id)
        assert db_item is not None
        self.assertEqual(db_item.title, "원래 제목")

    def test_delete_without_autocommit_is_rolled_back(self):
        created = self._repository(self.session).create(
            NoteModel(title="제목", content="내용")
        )
        assert created.id is not None
        repository = self._repository(self.session, autocommit=False)

        self.assertTrue(repository.delete(created.id))
        self.assertIsNone(self.session.get(DBTestModel, created.id))

        self.session.rollback()
        self.assertIsNotNone(self.session.get(DBTestModel, created.id))

    def test_create_with_default_autocommit_survives_rollback(self):
        repository = self._repository(self.session)

        created = repository.create(NoteModel(title="제목", content="내용"))
        assert created.id is not None

        self.session.rollback()
        self.assertIsNotNone(self.session.get(DBTestModel, created.id))


if __name__ == "__main__":
    unittest.main()
