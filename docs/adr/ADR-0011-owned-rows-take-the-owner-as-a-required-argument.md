---
id: ADR-0011
status: Accepted
date: 2026-12-31
scope:
  - python/aioia_core/types.py
  - python/aioia_core/repositories.py
  - python/aioia_core/factories/base_repository_factory.py
  - python/aioia_core/fastapi/base_owned_crud_router.py
supersedes: []
---

# ADR-0011: 주인이 있는 행의 CRUD는 주인을 필수 인자로 받는다

## Context

`CrudRepositoryProtocol`과 `BaseRepository`의 메서드는 `item_id`만 받는다. `BaseCrudRouter`는 이 모양의 저장소를 요구하고, 직접 등록하는 라우트는 관리자 전용이다.

소비처는 사용자마다 주인이 있는 행(내 글, 내 설정)도 같은 기반으로 만든다. 한 줄 상속으로 CRUD가 생기는 길이 이것뿐이기 때문이다. 이때 "요청한 사람이 주인인가"는 라우트마다 따로 확인해야 하고, 빠뜨려도 저장소는 그대로 동작한다. 빠뜨린 것을 알려 주는 것이 없다.

## 후보

1. **문서로만 안내한다.**
   - 장점: 바꿀 것이 없다.
   - 단점: 쉬운 길이 그대로라, 확인을 기억하는 일이 계속 소비처에 남는다.
2. **`BaseRepository`의 메서드에 선택 인자 `owner_id`를 더한다.**
   - 장점: 하위 호환을 지키고 클래스가 늘지 않는다.
   - 단점: 생략해도 타입 검사를 통과한다(확인함). 지금과 같다.
3. **주인을 필수 인자로 받는 계약과 기반 클래스를 따로 둔다.**
   - 장점: 주인을 빠뜨린 호출이 타입 검사에서 실패한다. 한 줄 상속으로 쓸 수 있다.
   - 단점: 클래스가 늘고, 주인 열이 그 표에 있는 경우만 바로 쓸 수 있다.
4. **팩토리가 주인을 받아, 그 주인에 묶인 저장소를 만든다.**
   - 장점: 메서드 인자가 짧다.
   - 단점: 메서드 모양이 `CrudRepositoryProtocol`과 같아져, 묶이지 않은 저장소를 넘겨도 타입 검사를 통과한다(확인함). 주인이 둘인 흐름에는 저장소가 둘 필요하다.
5. **세션 이벤트로 모든 조회에 주인 조건을 붙인다.**
   - 장점: 호출하는 쪽이 신경 쓸 것이 없다.
   - 단점: 주인을 요청 문맥에 숨겨 두어야 하고, 빠진 것이 타입 검사가 아니라 실행 중에 드러난다. 관리자·내부 작업은 끄는 길이 따로 필요하다.

## Decision

후보 3을 고른다.

- **계약** `OwnedCrudRepositoryProtocol`: `get_by_id`, `get_all`, `create`, `update`, `delete`가 모두 `owner_id`를 키워드 필수 인자로 받는다. 기본값은 없다.
- **구현** `BaseOwnedRepository`: `owner_field`로 주인 열을 받아 모든 쿼리의 조건에 넣는다. 읽은 뒤 비교하지 않는다. 남의 것은 없는 것과 같은 결과(`None`, `False`, 빈 목록)를 돌려준다.
- `create`는 스키마가 무엇을 담든 `owner_id`를 주인 열에 쓴다. `update`는 주인 열을 바꾸지 않는다.
- 빈 문자열이나 `None`인 `owner_id`는 `ValueError`다.
- **라우터** `BaseOwnedCrudRouter`: 모든 라우트가 주인 의존성으로 요청한 사람을 얻어 저장소에 넘긴다. `owner_dependency`는 기본값이 없다. 남의 것과 없는 것은 같은 `404`, `code=RESOURCE_NOT_FOUND`다.
- 라우터는 세션을 만들지 않고 앱의 `db_dependency`를 받는다. 주인 의존성이 같은 함수에 의존하면 저장소와 한 세션을 쓴다.
- 선택 인자 `find_owner_dependency`는 주인이 아직 없는 요청자에게 `None`을 준다. 생성 밖의 네 라우트가 쓴다. 목록은 비고 단건은 `404`다. 생략하면 `owner_dependency`를 쓴다.
- 주인 ID의 타입은 제네릭(`bound=str`)이다. 소비처는 `NewType`을 넘겨 날 문자열을 막을 수 있다.
- 주인용 팩토리는 `BaseOwnedRepositoryFactory`다.

## Rationale

- 빠뜨리는 실수가 보이지 않는 것이 문제이므로, 빠뜨릴 수 없는 모양을 고른다(ADR-0010과 같은 까닭). 이 레포의 mypy와 pyright로 확인했다.

  | 잘못된 코드 | 결과 |
  |---|---|
  | `owner_id`를 빠뜨리고 다섯 메서드를 부름 | 오류 |
  | `NewType` 주인 자리에 날 문자열을 넘김 | 오류 |
  | 주인 저장소를 `CrudRepositoryProtocol` 자리에 넘김 | 오류 |
  | CRUD 저장소를 `OwnedCrudRepositoryProtocol` 자리에 넘김 | 오류 |
  | 두 팩토리에 서로의 저장소 클래스를 넘김 | 오류 |

- 메서드 이름을 CRUD와 같게 둔 이유: 익숙한 이름이어야 쉬운 길이 된다. 인자가 달라 두 계약은 서로 대신할 수 없다.
- `BaseOwnedRepository`가 `BaseRepository`를 상속하지 않는 이유: 상속하면 `item_id`만 받는 메서드가 함께 열린다. 쿼리는 두 클래스가 `_ScopedCrudRepository`에서 함께 쓴다.
- 빈 주인을 거부하는 이유: `열 == None`은 `IS NULL`이 되어 주인 없는 행과 맞는다.
- 앱이 세션 의존성을 넘기는 이유: 주체를 DB에 두는 소비처는 주인 의존성이 세션을 쓴다. 라우터가 세션을 안에서 만들면 먼저 넘겨야 하는 주인 의존성이 그 세션을 받을 수 없다. 소비처의 의존성으로 PostgreSQL에서 확인하니, 새 주체가 다른 세션에 있어 생성이 외래 키 위반으로 실패했다.
- `BaseCrudRouter`와 생성자가 다른 원인: `BaseCrudRouter`는 요청자 확인(JWT, 관리자 여부)과 세션 열기를 라우터 안에서 한다. 관리자 전용이면 확인 방법이 하나라 안에 두어도 되지만, 주인을 확인하는 방법은 앱마다 다르고 그 확인이 세션을 쓸 수 있다. 그래서 둘 다 밖에서 받는다.
- 선례(2027-01-02에 각 문서와 기본 브랜치 소스로 확인): FastCRUD와 fastapi-crudrouter는 앱의 세션 의존성과 라우트별 의존성 목록을 받는다. FastAPI Users는 인증을 라우터와 별개인 `Authenticator`에 두고, `current_user(optional=True)`는 로그인하지 않은 요청에 `None`을 준다. Django REST Framework는 뷰 클래스의 `authentication_classes`·`permission_classes`로 인증 부품을 고른다. 생성용과 조회용 주인 의존성을 나눈 예는 이 네 곳에서 찾지 못했다.
- 주인을 찾는 의존성을 따로 받는 이유: 처음 저장할 때 주인을 만드는 앱은 읽기만 한 요청에 행을 만들지 않아야 한다. 하나만 받으면 만들거나, 주인이 없는 요청이 서버 오류가 된다.
- 목록 라우트가 `filters`·`sort`를 받지 않는 이유: 받으려면 허용 필드를 선언해야 하고(ADR-0010), 기본 라우트가 대신 정할 수 없다.
- `404` 하나로 답하는 이유: `403`은 그 ID의 행이 있다는 것을 알려 준다.

## Consequences

- 하위 호환을 깨지 않는다. `BaseRepository`, `BaseRepositoryFactory`, `BaseCrudRouter`의 공개 모양은 그대로다.
- 사용자가 자기 행에 부르는 라우트는 `BaseOwnedRepository`와 `BaseOwnedCrudRouter`로 만든다. `BaseCrudRouter`는 모든 행을 보는 관리자 라우트에 쓴다.
- 한 표를 공개 조회와 주인의 쓰기가 함께 쓰면 저장소를 둘로 나눈다. 한 계약이 두 프로토콜을 함께 상속하면 `item_id`만 받는 메서드가 다시 열린다.
- 타입 검사가 막지 못하는 것은 소비처의 테스트와 리뷰가 본다.
  - 하위 클래스가 더한 메서드가 `_owner_scope`를 쓰지 않는 것
  - `owner_id`에 기본값을 준 자체 계약
  - 인증하지 않은 값으로 주인 ID를 만드는 것
  - `owner_dependency`와 `find_owner_dependency`가 한 요청자를 서로 다른 주인으로 답하는 것
- `BaseCrudRouter`는 `db_session_factory`를 받고 이 라우터는 `db_dependency`를 받는다. 앱이 세션을 열고 닫는 의존성을 쓴다.
- 주인이 다른 표를 거쳐 정해지는 행(부모의 주인)은 `_owner_scope`를 오버라이드해야 하고, `create`도 따로 써야 한다. 이 PR은 그 경우의 기반을 주지 않는다.

## 재검토 조건

- 부모를 거쳐 주인이 정해지는 표에서 같은 오버라이드가 소비처마다 반복되면, 그 모양을 기반으로 올린다.
- 한 행을 여러 사람이 함께 고치거나 권한에 단계가 생기면, 주인 하나를 받는 이 모양으로는 부족하다.
- 이 계약을 쓴 뒤에도 주인 확인 누락이 나오면, 위의 "막지 못하는 것" 가운데 무엇이었는지 보고 기계 검사를 더할지 정한다.
