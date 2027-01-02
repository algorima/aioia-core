---
id: ADR-0012
status: Accepted
date: 2027-01-02
scope:
  - python/aioia_core/fastapi/db_session_dependency.py
  - python/aioia_core/fastapi/token_user_dependency.py
  - python/aioia_core/fastapi/base_crud_router.py
supersedes: []
---

# ADR-0012: 세션 의존성과 토큰 사용자 의존성은 라우터 밖의 함수로 둔다

## Context

`BaseCrudRouter`는 DB 세션을 여는 일과 bearer 토큰에서 사용자 ID를 읽는 일을 생성자 안에서 만든다. 이 두 의존성은 라우터 객체를 만들어야 꺼낼 수 있다. `BaseCrudRouter`가 아닌 라우트나 주인 의존성을 만드는 소비처는 같은 코드를 다시 써야 한다.

## 후보

1. **그대로 둔다.**
   - 장점: 바꿀 것이 없다.
   - 단점: 소비처마다 세션 의존성과 토큰 확인을 따로 만든다.
2. **`BaseCrudRouter`가 의존성을 인자로 받게 바꾼다.**
   - 장점: 두 라우터의 생성자가 같은 모양이 된다.
   - 단점: 기존 생성자를 쓰는 모든 곳에 영향이 있고, 지금 필요한 것보다 크다.
3. **두 의존성을 만드는 함수를 따로 두고, `BaseCrudRouter`는 안에서 그것을 쓴다.**
   - 장점: 하위 호환을 지키고, 라우터 밖에서도 같은 확인 규칙을 쓴다.
   - 단점: 공개 함수가 둘 늘어난다.

## Decision

후보 3을 고른다.

- `create_db_session_dependency(db_session_factory)`: 요청마다 세션을 열고 닫는 의존성을 만든다.
- `create_token_user_id_dependency(jwt_secret_key, jwt_audience=None, jwt_accepted_token_type=None)`: 토큰의 `sub`를 돌려주는 의존성을 만든다. 토큰이 없으면 `None`, 받아들이지 않는 토큰이면 `401`이다.
- `BaseCrudRouter`의 생성자와 응답은 바꾸지 않는다.

## Rationale

- 토큰 확인 규칙(ADR-0002)이 한 곳에 있어야 라우터 밖의 확인이 규칙을 빠뜨리지 않는다.
- 비밀 키가 빈 문자열이면 함수를 만들 때 `ValueError`를 낸다. 라우터 밖에서 쓰는 의존성은 주인을 정하는 데 쓰일 수 있어, 설정이 빠진 것을 요청 전에 알아야 한다. `BaseCrudRouter`가 키 없이 모든 요청을 비로그인으로 보는 동작은 그대로다.
- 인증을 CRUD 라우터와 별개인 부품으로 두는 것은 FastAPI Users의 `Authenticator.current_user`에 선례가 있다(2027-01-02 확인).

## Consequences

- 하위 호환을 깨지 않는다.
- 토큰 의존성은 사용자가 있는지 조회하지 않는다. 지워진 계정을 거부해야 하는 라우트는 따로 확인한다.
- 주인 의존성으로 쓰려면 `None`일 때 `401`을 내는 함수로 감싼다.
- `BaseCrudRouter`는 여전히 자기 세션 의존성을 만든다. 그 라우터의 라우트와 세션을 함께 쓰려면 지금처럼 `router.get_db_dep`을 쓴다.

## 재검토 조건

- `BaseCrudRouter`에도 앱의 세션 의존성을 넘겨야 하는 경우가 나오면 후보 2를 다시 본다.
- 토큰을 읽는 의존성에 사용자 조회까지 필요한 소비처가 반복되면 그 함수를 따로 둘지 정한다.
