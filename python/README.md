# AIoIA Core (Python)

AIoIA 프로젝트 공통 Python 인프라 라이브러리

## 설치

```bash
pip install aioia-core
```

## 포함 기능

- **Database**: SQLAlchemy Base, BaseModel, BaseRepository (CRUD)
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

### 라우터 밖에서 쓰는 세션과 토큰 의존성

```python
from aioia_core.fastapi import (
    create_db_session_dependency,
    create_token_user_id_dependency,
)

get_db = create_db_session_dependency(session_factory)  # 한 번 만들어 같은 함수를 넘깁니다
get_user_id = create_token_user_id_dependency(jwt_secret_key)
```

- `get_user_id`는 토큰의 `sub`를 돌려줍니다. 토큰이 없으면 `None`, 받아들이지 않는 토큰이면 401입니다. `jwt_audience`·`jwt_accepted_token_type`은 `BaseCrudRouter`와 같습니다.
- 사용자가 있는지는 조회하지 않습니다. 로그인이 필요한 라우트는 `None`일 때 401을 내야 합니다.

## 요구사항

- Python 3.10-3.12

## 라이선스

Apache 2.0
