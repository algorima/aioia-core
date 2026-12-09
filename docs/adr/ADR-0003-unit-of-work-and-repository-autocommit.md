---
id: ADR-0003
status: Accepted
date: 2026-12-08
scope:
  - python/aioia_core/types.py
  - python/aioia_core/repositories.py
supersedes: []
---

# ADR-0003: 여러 쓰기를 묶는 트랜잭션은 호출자가 UnitOfWork로 끝내고, 저장소는 생성할 때 autocommit으로 커밋 여부를 정한다

## Context

`BaseRepository`의 `create`·`update`·`delete`는 끝에서 무조건 `db_session.commit()`을 부른다. 한 흐름에서 여러 저장소에 쓰고 한꺼번에 커밋하거나 되돌려야 할 때(예: 결제 기록과 구독 갱신), 이 저장소를 쓰면 첫 쓰기에서 이미 커밋되어 뒤의 실패를 되돌릴 수 없다.

소비처 buppy는 이 문제를 각자 다른 방식으로 풀고 있다.

| 방식 | 저장소 | 커밋을 정하는 곳 |
|---|---|---|
| 생성자 플래그 + 메서드 인자 (혼합) | 결제·사용자 프로필 저장소 | 생성자 `autocommit`이 `False`면 flush만 하고, 유스케이스가 `UnitOfWork`(같은 `Session`)로 커밋한다. 다만 `_commit_or_flush(commit: bool = True)`와 `create_payment(..., commit: bool = True)`처럼 메서드별 `commit` 인자도 함께 받는다. 각 저장소가 같은 `__init__`과 `_commit_or_flush`를 복사해 두었다 |
| 메서드 인자 | 연습·크레딧 저장소 (aidol 모듈) | 쓰기 메서드마다 `commit: bool`을 받는다. 유스케이스가 `commit=False`로 여러 번 쓰고 마지막 호출에 `commit=True`를 넘겨 트랜잭션을 끝낸다 |

메서드 인자 방식은 트랜잭션의 끝이 "마지막에 부른 저장소 메서드의 인자"에 숨는다. 호출 순서를 바꾸거나 쓰기를 하나 더하면 커밋이 빠지거나 일찍 일어난다. 또 buppy의 `UnitOfWork` 프로토콜은 본체 `use_cases/protocols.py`에 있어서, 앱 코드를 import할 수 없는 aidol 모듈은 쓸 수 없다. aidol은 이미 이 패키지를 import한다.

## 후보

1. **메서드마다 `commit` 인자를 둔다.**
   - 장점: 저장소 하나로 커밋하는 호출과 안 하는 호출을 섞을 수 있다.
   - 단점: 트랜잭션 경계가 저장소 호출 인자에 흩어진다. `BaseRepository`의 공개 메서드 시그니처가 모두 바뀐다.
2. **생성자 `autocommit` + 호출자의 `UnitOfWork`.**
   - 장점: 트랜잭션을 끝내는 곳이 호출자 코드에 `commit()`으로 드러난다. 기본값을 `True`로 두면 기존 사용처의 동작이 그대로다. SQLAlchemy `Session`이 `UnitOfWork`를 그대로 만족해 구현체가 필요 없다.
   - 단점: 한 저장소 인스턴스 안에서 커밋 여부를 호출마다 바꿀 수 없다. 필요하면 인스턴스를 둘 만든다.
3. **세션을 감싼 UnitOfWork 클래스가 저장소를 만들어 준다(저장소 레지스트리).**
   - 장점: 트랜잭션과 저장소 생성이 한곳에 모인다.
   - 단점: 소비처의 팩토리·DI 구조를 바꿔야 하고, 이 패키지가 소비처 저장소 목록을 알아야 한다. "범용성"에 맞지 않는다.

## Decision

후보 2를 택한다. `aioia_core.types.UnitOfWork`(`commit`, `rollback`)를 공개하고, 세션으로 쓰는 저장소의 공통 기반 `aioia_core.repositories.BaseSessionRepository(db_session, *, autocommit=True)`를 둔다. `BaseRepository`는 `BaseSessionRepository`를 상속하고 키워드 전용 인자 `autocommit`을 받으며, 쓰기 메서드는 `_commit_or_flush()`로 끝난다.

## Rationale

- 트랜잭션 경계는 흐름을 아는 호출자(유스케이스)가 정해야 하고, 저장소는 흐름을 모른다. 후보 1은 이 판단을 저장소 호출마다 다시 묻는다.
- buppy가 결제·프로필 저장소에서 생성자 플래그를 이미 운영하고 있어(메서드별 `commit` 인자와 섞인 혼합형), 검증된 방식에서 메서드 인자를 걷어 내고 패키지로 올리는 것이다.
- `autocommit`을 키워드 전용 인자로 맨 뒤에 두어 기존 위치 인자 호출을 깨지 않는다.

## Consequences

- 이름: 공통 기반 클래스는 이 레포의 기반 클래스 선례(`BaseRepository`, `BaseRepositoryFactory`, `BaseCrudRouter`)를 따라 `Base` 접두어를 붙여 `BaseSessionRepository`로 한다. 고르지 않은 이름: `SessionRepository`(기반 클래스가 아니라 "세션 엔티티의 저장소"로 읽히고, `BaseRepository`가 그것을 상속해 is-a 관계가 어색하다), `TransactionalRepository`(트랜잭션을 소유한다는 뜻으로 읽히지만 이 클래스는 커밋 여부만 정한다), `SessionBoundRepository`(선례와 달리 `Base` 접두어가 없다).
- 소비처 이전: buppy의 결제·프로필 저장소가 `BaseSessionRepository._commit_or_flush()`(`commit` 인자 없음)로 바꿀 때, 메서드별 `commit` 인자를 넘기던 호출처는 인자를 걷어 내고 호출자 쪽 `commit()`으로 옮겨야 한다. 이전은 별도 PR이다.
- 하위 호환: 기본값이 `autocommit=True`라 기존 `BaseRepository` 사용처의 동작은 바뀌지 않는다.
- `autocommit=False`인 저장소의 쓰기는 flush까지만 한다. 호출자가 `commit()`을 부르지 않으면 세션을 닫을 때 버려진다.
- `BaseRepository`를 쓰지 않는 저장소도 `BaseSessionRepository`를 상속하고 쓰기 끝에서 `_commit_or_flush()`를 부르면 같은 규칙을 따른다.
- `BaseRepositoryFactory.create_repository(db_session)`는 저장소를 `repository_class(db_session)`로 만들므로 `autocommit`을 넘기지 않는다. `autocommit=False` 저장소는 호출자가 직접 만든다. 팩토리에 인자를 더하는 일은 필요가 생기면 따로 정한다.

## 재검토 조건

- 한 트랜잭션 안에서 저장소 인스턴스를 둘 만드는 일이 흔해지면 후보 3을 다시 본다.
- 비동기 세션(`AsyncSession`)을 지원하게 되면 `UnitOfWork`에 비동기 판을 더할지 정한다.
