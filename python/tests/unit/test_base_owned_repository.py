from __future__ import annotations

from typing import NewType

from pydantic import BaseModel
from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from aioia_core.models import BaseModel as DBBaseModel
from aioia_core.repositories import BaseOwnedRepository
from aioia_core.testing import DatabaseTestCase

OwnerId = NewType("OwnerId", str)

ALICE = OwnerId("alice")
BOB = OwnerId("bob")


class Note(BaseModel):
    id: str
    owner_id: str
    title: str


class NoteCreate(BaseModel):
    title: str
    owner_id: str | None = None


class NoteUpdate(BaseModel):
    title: str | None = None
    owner_id: str | None = None


class DBNote(DBBaseModel):
    __tablename__ = "test_owned_notes"

    owner_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)


def to_note(db_note: DBNote) -> Note:
    return Note(id=db_note.id, owner_id=db_note.owner_id, title=db_note.title)


class NoteRepository(
    BaseOwnedRepository[Note, DBNote, NoteCreate, NoteUpdate, OwnerId]
):
    def __init__(self, db_session: Session):
        super().__init__(
            db_session=db_session,
            db_model=DBNote,
            convert_to_model=to_note,
            convert_to_db_model=lambda schema: schema.model_dump(exclude_unset=True),
            owner_field="owner_id",
        )


class TestBaseOwnedRepository(DatabaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.repository = NoteRepository(self.session)
        self.alice_note = self.repository.create(
            NoteCreate(title="alice's"), owner_id=ALICE
        )
        self.bob_note = self.repository.create(NoteCreate(title="bob's"), owner_id=BOB)

    def test_create_stores_the_given_owner(self) -> None:
        self.assertEqual(self.alice_note.owner_id, "alice")

    def test_create_ignores_an_owner_named_in_the_schema(self) -> None:
        note = self.repository.create(
            NoteCreate(title="mine", owner_id="bob"), owner_id=ALICE
        )

        self.assertEqual(note.owner_id, "alice")

    def test_get_by_id_returns_the_owners_item(self) -> None:
        found = self.repository.get_by_id(self.alice_note.id, owner_id=ALICE)

        assert found is not None
        self.assertEqual(found.title, "alice's")

    def test_get_by_id_hides_another_owners_item(self) -> None:
        self.assertIsNone(self.repository.get_by_id(self.bob_note.id, owner_id=ALICE))

    def test_get_all_lists_only_the_owners_items(self) -> None:
        items, total = self.repository.get_all(owner_id=ALICE)

        self.assertEqual(total, 1)
        self.assertEqual([item.id for item in items], [self.alice_note.id])

    def test_get_all_filters_cannot_reach_another_owner(self) -> None:
        items, total = self.repository.get_all(
            owner_id=ALICE,
            filters=[
                {
                    "operator": "or",
                    "value": [
                        {"field": "owner_id", "operator": "eq", "value": "bob"},
                        {"field": "title", "operator": "contains", "value": "bob"},
                    ],
                }
            ],
        )

        self.assertEqual((items, total), ([], 0))

    def test_update_changes_the_owners_item(self) -> None:
        updated = self.repository.update(
            self.alice_note.id, NoteUpdate(title="renamed"), owner_id=ALICE
        )

        assert updated is not None
        self.assertEqual(updated.title, "renamed")

    def test_update_leaves_another_owners_item_untouched(self) -> None:
        updated = self.repository.update(
            self.bob_note.id, NoteUpdate(title="stolen"), owner_id=ALICE
        )

        self.assertIsNone(updated)
        still = self.repository.get_by_id(self.bob_note.id, owner_id=BOB)
        assert still is not None
        self.assertEqual(still.title, "bob's")

    def test_update_never_changes_the_owner(self) -> None:
        updated = self.repository.update(
            self.alice_note.id,
            NoteUpdate(title="renamed", owner_id="bob"),
            owner_id=ALICE,
        )

        assert updated is not None
        self.assertEqual(updated.owner_id, "alice")
        self.assertEqual(updated.title, "renamed")

    def test_delete_removes_the_owners_item(self) -> None:
        self.assertTrue(self.repository.delete(self.alice_note.id, owner_id=ALICE))
        self.assertIsNone(self.repository.get_by_id(self.alice_note.id, owner_id=ALICE))

    def test_delete_leaves_another_owners_item(self) -> None:
        self.assertFalse(self.repository.delete(self.bob_note.id, owner_id=ALICE))
        self.assertIsNotNone(self.repository.get_by_id(self.bob_note.id, owner_id=BOB))

    def test_an_empty_owner_is_refused_by_every_method(self) -> None:
        nobody = OwnerId("")
        calls = [
            lambda: self.repository.get_by_id(self.alice_note.id, owner_id=nobody),
            lambda: self.repository.get_all(owner_id=nobody),
            lambda: self.repository.create(NoteCreate(title="x"), owner_id=nobody),
            lambda: self.repository.update(
                self.alice_note.id, NoteUpdate(title="x"), owner_id=nobody
            ),
            lambda: self.repository.delete(self.alice_note.id, owner_id=nobody),
        ]

        for call in calls:
            with self.assertRaises(ValueError):
                call()

    def test_a_missing_owner_is_refused(self) -> None:
        # ``column == None`` would compile to IS NULL and match ownerless rows.
        with self.assertRaises(ValueError):
            self.repository.get_all(owner_id=None)  # type: ignore[arg-type]

    def test_an_owner_field_the_model_lacks_is_refused_at_construction(self) -> None:
        with self.assertRaises(ValueError):
            BaseOwnedRepository[Note, DBNote, NoteCreate, NoteUpdate, OwnerId](
                db_session=self.session,
                db_model=DBNote,
                convert_to_model=to_note,
                convert_to_db_model=lambda schema: schema.model_dump(),
                owner_field="user_id",
            )
