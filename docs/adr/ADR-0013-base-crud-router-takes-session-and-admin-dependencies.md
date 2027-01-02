---
id: ADR-0013
status: Accepted
date: 2027-01-02
scope:
  - python/aioia_core/fastapi/base_crud_router.py
  - python/aioia_core/fastapi/admin_user_dependency.py
  - python/aioia_core/fastapi/user_role_dependency.py
supersedes: []
---

# ADR-0013: BaseCrudRouter는 세션과 관리자 확인 의존성을 앱에서 받는다

## Context

`BaseCrudRouter`는 `db_session_factory`, `user_info_provider`, `jwt_*`를 받아 세션을 열고 관리자를 확인하는 일을 안에서 만든다. 주인 행 라우터(`BaseOwnedCrudRouter`)는 둘 다 의존성으로 받는다. 같은 앱에서 두 라우터를 만드는 방법과 세션을 함께 쓰는 방법이 다르다. ADR-0012는 이 변경을 "재검토 조건"에 남겼고, 두 생성자를 지금 맞추기로 정했다.

## 후보

1. **`BaseCrudRouter`는 그대로 두고 `BaseOwnedCrudRouter`가 `db_session_factory`를 받는다.**
   - 장점: 기존 소비처가 바꿀 것이 없다.
   - 단점: 주인 의존성이 라우터와 세션을 함께 쓸 수 없다.
2. **`BaseCrudRouter`의 인자를 바로 바꾼다.**
   - 장점: 코드가 한 가지 모양만 가진다.
   - 단점: 옛 인자를 쓰는 소비처와 라이브러리가 한꺼번에 바꿔야 한다. `trade-safety` 1.13.1은 옛 인자를 쓰고 `aioia-core<6.0.0`을 요구해, 소비 앱이 새 버전을 설치할 수 없다.
3. **새 인자를 더하고 옛 인자를 폐기 예정으로 둔다.**
   - 장점: 소비처가 하나씩 옮긴다.
   - 단점: 옮기는 동안 생성자가 두 모양을 모두 받는다.

## Decision

후보 3을 고른다. 세 단계로 옮긴다.

1. 5.x: `db_dependency`와 `admin_dependency`를 더한다. 옛 인자는 `DeprecationWarning`을 내며 전과 같이 동작한다.
2. 소비처와 라우터를 만드는 라이브러리(`trade-safety`)가 새 인자로 옮기고, 라이브러리는 6.0을 허용한다.
3. 6.0: 옛 인자와 `manager_factory`를 지운다.

- `admin_dependency`를 생략하면 모든 관리자 라우트가 `403`이다. 확인 방법 없이 만든 라우터는 지금처럼 닫혀 있다.
- 두 모양은 섞을 수 없다.
- `db_dependency`로 만든 라우터는 사용자를 모른다. `get_current_user_id_dep`·`get_current_user_role_dep`을 두지 않는다.
- `create_user_role_dependency`와 `create_admin_user_dependency`를 공개한다. 옛 모양의 라우터도 같은 코드로 확인한다.

## Rationale

- 세션을 밖에서 받아야 DB를 쓰는 의존성이 저장소와 한 세션을 쓴다(ADR-0011).
- 관리자 확인을 의존성 하나로 받으면 라우터가 토큰 형식과 사용자 저장 방식을 몰라도 된다.
- 사용자 관련 속성을 `None`으로 두지 않고 아예 두지 않는 이유: `None`이면 그것을 읽는 하위 클래스가 조용히 비로그인으로 동작할 수 있다. 없으면 바로 실패한다.
- 역할 의존성을 따로 받는 이유: 관리자 확인과 하위 클래스의 라우트가 같은 함수를 쓰면 한 요청에서 사용자를 한 번만 조회한다.

## Consequences

- 5.x에서는 하위 호환을 지킨다. 옛 인자를 쓰는 라우터의 OpenAPI는 같다.
- 옛 인자를 쓰는 소비처에는 경고가 뜬다.
- 하위 클래스가 `get_current_user_id_dep`, `get_current_user_role_dep`, `user_info_provider`를 읽으면, 새 모양으로 옮길 때 자기 생성자에서 받아야 한다.
- 앱은 의존성 함수를 한 번 만들어 라우터들에 넘긴다.

## 재검토 조건

- `trade-safety`처럼 라우터를 만드는 라이브러리가 새 인자로 옮기지 못하면 6.0의 시점을 다시 정한다.
- 관리자 말고 다른 역할의 확인이 여러 소비처에서 반복되면 역할을 인자로 받는 함수를 둔다.
