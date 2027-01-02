# AIoIA Core (Python)

AIoIA 프로젝트 공통 Python 인프라 라이브러리

## 설치

```bash
pip install aioia-core
```

## 포함 기능

- **Database**: SQLAlchemy Base, BaseModel, BaseRepository (CRUD)
- **FastAPI**: BaseCrudRouter (관리자 전용 CRUD. 세션과 관리자 확인 의존성을 앱에서 받음. 하위 클래스가 `_parse_query_params`를 부를 때는 클라이언트가 거르고 정렬할 수 있는 필드를 `allowed_fields`로 선언)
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

### 관리자 CRUD 라우터

```python
from aioia_core.fastapi import (
    BaseCrudRouter,
    create_admin_user_dependency,
    create_user_role_dependency,
)

get_user_role = create_user_role_dependency(
    user_id_dependency=get_user_id,
    db_dependency=get_db,
    user_info_provider=user_info_provider,
)
require_admin = create_admin_user_dependency(
    user_id_dependency=get_user_id,
    user_role_dependency=get_user_role,
)

router = BaseCrudRouter(
    model_class=Item,
    create_schema=ItemCreate,
    update_schema=ItemUpdate,
    db_dependency=get_db,
    admin_dependency=require_admin,  # 생략하면 관리자 라우트는 모두 403
    repository_factory=item_repository_factory,
    resource_name="items",
    tags=["Items"],
).get_router()
```

- `get_db`와 `get_user_id`는 위의 두 함수로 만든 것입니다. 앱에서 한 번 만들어 라우터들이 함께 씁니다.
- `db_session_factory`·`user_info_provider`·`jwt_*` 인자는 폐기 예정입니다. 지금은 경고와 함께 동작하고 6.0에서 지웁니다(ADR-0013). 새 인자와 섞어 넘기면 `ValueError`입니다.
- `db_dependency`로 만든 라우터에는 `get_current_user_id_dep`·`get_current_user_role_dep`이 없습니다. 이것이 필요한 하위 클래스는 생성자에서 직접 받습니다.

## 요구사항

- Python 3.10-3.12

## 라이선스

Apache 2.0
