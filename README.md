# AIoIA Core

FastAPI + Next.js 풀스택 프로젝트용 공통 인프라

## 설치

```bash
pip install aioia-core        # Python
npm install @aioia/core       # TypeScript
```

## Python

**5줄로 완전한 CRUD API (JWT, Sentry, OpenAPI 포함)**

```python
from aioia_core.fastapi import BaseCrudRouter

router = BaseCrudRouter(
    model_class=User, create_schema=UserCreate, update_schema=UserUpdate,
    db_session_factory=SessionLocal, repository_factory=UserRepositoryFactory(),
    role_provider=MyRoleProvider(), jwt_secret_key=settings.jwt_secret,
    resource_name="users", tags=["Users"]
)
app.include_router(router.get_router())

# GET /users, POST /users, GET /users/{id}, PATCH /users/{id}, DELETE /users/{id}
```

**복잡한 필터**

```python
# (role=admin AND active=true) OR email contains "@company.com"
filters = [{
    "operator": "or",
    "value": [
        {"operator": "and", "value": [
            {"field": "role", "operator": "eq", "value": "admin"},
            {"field": "active", "operator": "eq", "value": True}
        ]},
        {"field": "email", "operator": "contains", "value": "@company.com"}
    ]
}]
users, total = repository.get_all(filters=filters)
```

## TypeScript

**Zod 검증 + Sentry 통합**

```typescript
import { BaseCrudRepository } from "@aioia/core";
import { z } from "zod";

const userSchema = z.object({
  id: z.string(),
  name: z.string(),
  email: z.string().email(),
});

class UserRepository extends BaseCrudRepository<User> {
  resource = "users";
  protected getDataSchema() { return userSchema; }
}

const { data, total } = await repo.getList({
  filters: [{ field: "email", operator: "contains", value: "@company.com" }],
  sorters: [{ field: "createdAt", order: "desc" }]
});
```

## 목록 API 규격

`BaseCrudRouter`의 `GET /{resource}`와 `BaseCrudRepository.getList`가 공유하는 규격입니다. 쿼리 키는 camelCase입니다.

| 쿼리 키 | 값 | 기본값 |
|---|---|---|
| `current` | 페이지 번호 (1부터) | `1` |
| `pageSize` | 페이지당 항목 수 (1~100) | `10` |
| `sort` | `[["field", "asc\|desc"], ...]` JSON | 없음 |
| `filters` | 필터 객체 배열 JSON (위 "복잡한 필터" 형식) | 없음 |

응답은 `{"data": [...], "total": N}`입니다. `sort`와 `filters`의 필드명은 camelCase로 보내면 서버가 snake_case로 변환합니다. 목록 라우트를 직접 정의할 때도 같은 쿼리 키를 받아야 클라이언트와 호환됩니다.

### 필터·정렬을 받을 필드 (Python)

기본으로 `BaseCrudRouter`는 `filters`와 `sort`에 적힌 필드를 검사하지 않습니다. 저장소 모델의 모든 컬럼이 대상이고, 응답 스키마에서 뺀 컬럼도 결과 수와 순서로 값이 드러납니다. 관리자가 아닌 호출자에게 목록을 열 때는 아래 키워드 전용 옵션으로 받을 필드를 정하세요.

| 옵션 | 효과 |
|---|---|
| `filterable_fields` | `filters`에 쓸 수 있는 필드. 그 밖의 필드는 `or`/`and` 그룹 안에 있어도 400 (`INVALID_QUERY_PARAMS`) |
| `sortable_fields` | `sort`에 쓸 수 있는 필드. 그 밖의 필드는 400 (`INVALID_QUERY_PARAMS`) |

```python
router = BaseCrudRouter(
    ...,
    filterable_fields=["status", "created_at"],
    sortable_fields=["created_at"],
)
```

- 필드 이름은 snake_case로 적습니다. 클라이언트가 보낸 camelCase 이름은 변환한 뒤 비교합니다.
- 두 옵션은 독립입니다. `None`(기본값)은 검사하지 않고, 빈 목록은 어떤 필드도 받지 않습니다.
- 목록 라우트를 직접 정의할 때는 `self._parse_query_params(sort, filters)`로 쿼리를 읽어야 이 검사를 받습니다. 서버가 거는 조건(소유자 등)은 그 결과에 더하세요.
- 근거와 후보: [ADR-0010](docs/adr/ADR-0010-base-crud-router-list-query-allow-lists.md)

## 토큰 검증 옵션 (Python)

`BaseCrudRouter`는 `Authorization: Bearer` JWT(HS256)를 검증합니다. 받아들일 토큰의 대상과 종류는 아래 키워드 전용 옵션으로 정합니다. 둘 다 기본값이 `None`이고, 넘기지 않으면 서명·만료·`sub`만 검사합니다.

| 옵션 | 효과 |
|---|---|
| `jwt_audience` | 이 라우터가 받는 대상. 토큰의 `aud`가 이 값이 아니면(목록이면 이 값을 포함하지 않으면) 401. `aud`가 없는 토큰은 통과 |
| `jwt_accepted_token_type` | 토큰의 종류를 담은 `type`·`token_type` claim 중 있는 것이 하나라도 이 값과 다르면 401(`null` 포함). 둘 다 있으면 둘 다 같아야 하고, 둘 다 없는 토큰은 통과 |

```python
router = BaseCrudRouter(
    ...,
    jwt_secret_key=settings.jwt_secret,
    jwt_audience="https://api.example.com",
    jwt_accepted_token_type="access",
)
```

- `jwt_audience`를 넘기지 않으면 `aud` claim이 있는 토큰은 모두 401입니다(python-jose 기본 동작).
- `jwt_audience`만으로는 `aud`가 없는 토큰이 막히지 않습니다. 발급자가 `aud`를 점진적으로 붙이는 이행을 위한 동작입니다.
- `jwt_accepted_token_type`은 `type`(flask-jwt-extended가 쓰는 이름)과 `token_type`(소비처의 인가 서버가 쓰는 이름) 두 claim을 봅니다. 그 밖의 이름의 claim은 읽지 않고, 종류 claim이 하나도 없는 토큰은 통과합니다.
- 옵션을 켜면 `type`이나 `token_type`을 토큰 종류가 아닌 다른 뜻으로 쓰는 토큰도 값이 다르면 401입니다. 그런 토큰을 받는 앱은 이 옵션을 켜지 마세요. 넘기지 않으면 두 claim을 읽지 않습니다.
- 빈 문자열이나 문자열이 아닌 값은 라우터를 만들 때 `ValueError`입니다. 빈 문자열은 검사를 끄지 않고 다른 규칙을 만들기 때문입니다. 아래는 그 값을 받아들였다면 일어날 일이라서 라우터를 통해서는 일어나지 않습니다.
  - 빈 `jwt_audience`: python-jose가 `""`를 다른 값처럼 비교합니다. `aud`가 없는 토큰, `aud`가 `""`인 토큰, `""`를 포함한 문자열 목록인 토큰만 통과하고 `aud`가 있는 나머지 토큰은 모두 401입니다(`[]`도 401). `jwt_audience`를 넘기지 않을 때와 다른 점은 `aud`가 `""`이거나 `""`를 포함한 문자열 목록인 토큰이 401이 아니라 통과한다는 것뿐입니다.
  - 빈 `jwt_accepted_token_type`: 값이 `""`가 아닌 종류 claim이 하나라도 있으면 401(`null` 포함)이고, 종류 claim이 없는 토큰은 통과합니다.
- 근거와 후보: [ADR-0002](docs/adr/ADR-0002-base-crud-router-accepted-token-audience-and-type.md)

## 주요 기능

### Python
- BaseCrudRouter: JWT 인증, 역할 기반 권한, Sentry, camelCase↔snake_case 자동 변환
- BaseRepository: 페이지네이션, 정렬, 중첩 필터 (or/and), Protocol 기반 타입 안전성
- Pydantic ↔ SQLAlchemy 분리

### TypeScript
- BaseCrudRepository: Zod 런타임 검증, Sentry 에러 리포팅
- BaseApiService: Server/Client 환경 추상화, 토큰 갱신

## 요구사항

- Python 3.10-3.12, FastAPI 0.115+
- TypeScript 5+, Next.js 14+
- Sentry (필수)
- PostgreSQL 권장 (SQLite는 개발용)

## 제약사항

- TypeScript는 Next.js 환경 가정 (`NEXT_PUBLIC_*`)
- Sentry 비활성화 불가
- ID는 UUID string (int 자동 증가 아님)

## 라이선스

Apache 2.0
