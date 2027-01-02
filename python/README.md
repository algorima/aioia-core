# AIoIA Core (Python)

AIoIA 프로젝트 공통 Python 인프라 라이브러리

## 설치

```bash
pip install aioia-core
```

## 포함 기능

- **Database**: SQLAlchemy Base, BaseModel, BaseRepository (CRUD)
- **주인이 있는 행**: `BaseOwnedRepository`, `BaseOwnedCrudRouter`. 모든 메서드와 라우트가 주인을 필수로 받아, 남의 행은 없는 것처럼 답합니다 (ADR-0011)
- **FastAPI**: BaseCrudRouter (JWT 인증, 선택 옵션 `jwt_audience`·`jwt_accepted_token_type`으로 받아들일 토큰의 대상과 종류 지정. 하위 클래스가 `_parse_query_params`를 부를 때는 클라이언트가 거르고 정렬할 수 있는 필드를 `allowed_fields`로 선언)
- **Errors**: 표준화된 에러 코드 및 응답
- **Settings**: DatabaseSettings, OpenAIAPISettings, JWTSettings
- **Testing**: 테스트 인프라 (fixtures, managers)

## 사용법

```python
from aioia_core import BaseModel, BaseRepository
from aioia_core.errors import ErrorResponse, RESOURCE_NOT_FOUND

# SQLAlchemy 모델
class MyModel(BaseModel):
    __tablename__ = "my_table"
    name: Mapped[str] = mapped_column(String)

# Repository 사용
repository = BaseRepository(session, MyModel)
```

### 사용자가 자기 행만 다루는 CRUD

```python
from typing import NewType

from aioia_core import BaseOwnedRepository, BaseOwnedRepositoryFactory
from aioia_core.fastapi import BaseOwnedCrudRouter

OwnerId = NewType("OwnerId", str)


class NoteRepository(BaseOwnedRepository[Note, DBNote, NoteCreate, NoteUpdate, OwnerId]):
    def __init__(self, db_session):
        super().__init__(db_session, DBNote, to_note, to_db_data, owner_field="owner_id")


repository.get_by_id(note_id, owner_id=owner_id)  # 남의 것이면 None
repository.get_by_id(note_id)                     # 타입 검사 오류

def get_db():  # 라우터와 주인 의존성이 함께 쓰는 세션
    with session_factory() as db:
        yield db


router = BaseOwnedCrudRouter[Note, NoteCreate, NoteUpdate, NoteRepository, OwnerId](
    model_class=Note,
    create_schema=NoteCreate,
    update_schema=NoteUpdate,
    db_dependency=get_db,
    repository_factory=BaseOwnedRepositoryFactory(repository_class=NoteRepository),
    owner_dependency=get_owner_id,  # 요청을 인증해 OwnerId를 돌려주는 FastAPI 의존성
    resource_name="notes",
    tags=["Notes"],
)
```

- 주인 의존성이 DB를 읽거나 쓰면 `Depends(get_db)`로 라우터와 같은 함수를 받습니다. FastAPI가 같은 세션을 주므로, 주인 의존성이 flush한 행이 새 항목과 함께 커밋됩니다.
- 처음 저장할 때 주인을 만드는 앱은 `find_owner_dependency`도 넘깁니다. 주인이 아직 없으면 `None`을 돌려주는 의존성입니다. 목록·단건·수정·삭제가 이것을 쓰고, 목록은 비어 있고 단건은 404가 됩니다. 생략하면 모든 라우트가 `owner_dependency`를 씁니다.

## 요구사항

- Python 3.10-3.12

## 라이선스

Apache 2.0
