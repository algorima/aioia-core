---
id: ADR-0010
status: Accepted
date: 2026-12-28
scope:
  - python/aioia_core/fastapi/base_crud_router.py
supersedes: []
---

# ADR-0010: BaseCrudRouter가 필터·정렬을 받을 필드를 소비처가 옵션으로 정한다

## Context

`BaseCrudRouter`의 목록 라우트는 `filters`와 `sort` 쿼리에서 읽은 필드 이름을 저장소의 `get_all`에 그대로 넘긴다. `BaseRepository.get_all`은 그 이름으로 DB 모델의 속성을 찾아(`getattr(self.db_model, field, None)`) 조회 조건과 정렬에 쓴다. 어느 쪽도 이름을 검사하지 않는다.

그래서 응답 스키마에서 뺀 컬럼도 필터와 정렬에 쓸 수 있다. 값은 응답에 없지만 결과 수와 순서가 값에 따라 달라진다. 응답 스키마에 없는 `secret` 컬럼을 둔 모델에 `BaseRepository`와 `BaseCrudRouter`를 붙여 요청한 결과다(이 PR의 코드, 옵션을 넘기지 않음).

| 요청 | 결과 |
|---|---|
| `filters=[{"field":"secret","operator":"startswith","value":"a"}]` | 200, `secret`이 `a`로 시작하는 행만 온다 |
| `sort=[["secret","desc"]]` | 200, `secret` 순서로 온다 |
| `filters=[{"field":"nope","operator":"eq","value":1}]` (없는 컬럼) | 200, 조건 없이 전부 온다 |
| `filters=[{"value":"x"}]` (`field`도 `operator`도 없음) | 200, 조건 없이 전부 온다 |

기본 목록 라우트는 관리자만 부를 수 있다. 문제가 커지는 곳은 소비처가 목록 라우트를 직접 정의해 관리자가 아닌 호출자에게 여는 경우다. README의 "목록 API 규격"은 그런 라우트도 같은 쿼리 키를 받으라고 하고, 소비처는 `_parse_query_params`를 불러 그 규격을 맞춘다.

소비처가 자기 라우터에서 필드를 검사할 수는 있다. 하지만 검사를 소비처마다 다시 쓰면 새 라우터가 부르는 것을 잊을 수 있고, 중첩된 `or`/`and` 그룹을 빠뜨리기 쉽다.

## 후보

1. **라우터 옵션으로 허용 목록을 받는다. 기본값은 검사하지 않음.** `filterable_fields`와 `sortable_fields`, 둘 다 기본값 `None`.
   - 장점: 넘기지 않으면 동작이 그대로다. 검사가 한 곳에 있다.
   - 단점: 넘기는 것을 잊은 라우터는 여전히 열려 있다.
2. **허용 목록을 받고, 기본값을 "아무 필드도 받지 않음"으로 둔다.**
   - 장점: 잊으면 기능이 안 될 뿐 값이 새지 않는다.
   - 단점: 지금 필터·정렬을 쓰는 모든 소비처의 목록 요청이 400이 된다. 하위 호환을 깬다.
3. **응답 스키마(`model_class`)의 필드만 자동으로 허용한다.**
   - 장점: 소비처가 적을 것이 없다.
   - 단점: 응답 스키마에 없는 컬럼으로 거르던 소비처의 동작이 모르는 사이에 바뀐다. 응답에 있는 필드라고 해서 모두 필터 대상으로 삼고 싶은 것도 아니다(색인이 없는 컬럼 등). 응답 스키마의 필드 이름과 DB 컬럼 이름이 다를 수도 있다.
4. **저장소(`BaseRepository.get_all`)에서 막는다.**
   - 장점: 라우터를 거치지 않는 호출도 막는다.
   - 단점: `get_all`은 서버 코드가 스스로 조건을 걸 때도 쓴다(예: 소유자 조건). 그 조건의 필드까지 허용 목록에 넣어야 하면, 클라이언트에게 열어 줄 필드와 서버가 쓰는 필드가 한 목록에 섞인다. 막아야 하는 것은 클라이언트가 보낸 이름이다.
5. **옵션 하나로 필터와 정렬을 함께 정한다.**
   - 장점: 파라미터가 하나다.
   - 단점: 정렬만 열고 싶은 필드(예: 생성 시각)와 필터만 열고 싶은 필드를 나눌 수 없다.

## Decision

후보 1을 고른다. `BaseCrudRouter.__init__`에 키워드 전용 파라미터 둘을 더한다.

```python
filterable_fields: Collection[str] | None = None,
sortable_fields: Collection[str] | None = None,
```

- `filterable_fields`: `filters` 쿼리에서 클라이언트가 쓸 수 있는 필드. 목록에 없는 필드를 쓴 필터는 `or`/`and` 그룹 안 어느 깊이에 있든 `400`, `code=INVALID_QUERY_PARAMS`다.
- `sortable_fields`: `sort` 쿼리에 대해 같다. 한 필드라도 목록에 없으면 정렬 전체를 거부한다.
- 두 옵션은 독립이다. 하나만 넘기면 다른 쿼리 키는 검사하지 않는다.
- `None`(기본값)이면 검사하지 않는다. 빈 목록은 `None`과 다르다. 그 쿼리 키로는 어떤 필드도 받지 않는다. 필드를 쓰지 않은 요청(`filters` 없음, `filters=[]`)은 통과한다.
- 필드 이름은 snake_case로 적는다. 클라이언트가 보낸 이름은 `decamelize`한 뒤 비교한다(`createdAt`은 `created_at`과 맞는다).
- `filterable_fields`가 켜져 있으면 필드 조건도 그룹도 아닌 항목(객체가 아닌 값, `field`도 `operator`도 없는 객체, `value`가 목록이 아닌 그룹, 문자열이 아닌 `field`)도 400이다. 저장소가 이런 항목을 어떻게 다룰지는 저장소 구현에 달려 있어서, 검사를 지난 것으로 볼 수 없다.
- 없는 컬럼과 허용하지 않은 컬럼은 같은 응답을 받는다. 응답으로 컬럼이 있는지 알 수 없다.
- 검사는 `_parse_query_params` 안에서 한다. 목록 라우트를 직접 정의한 소비처도 이 메서드를 부르면 검사를 받는다.
- 라우터를 만들 때 값을 검사해 `ValueError`를 낸다: 문자열 하나(글자 목록으로 읽힌다), 문자열이 아니거나 빈 항목, camelCase 항목(비교가 snake_case라 영원히 맞지 않는다).
- 라우터의 속성 `filterable_fields`, `sortable_fields`로 읽을 수 있다(`frozenset` 또는 `None`).

위 Context의 모델에 `filterable_fields=["title"], sortable_fields=["title"]`를 넘긴 결과다.

| 요청 | 결과 |
|---|---|
| `secret`으로 필터 | 400 (`Filtering by 'secret' is not allowed.`) |
| `or` 그룹 안에서 `secret`으로 필터 | 400 |
| `secret`으로 정렬 | 400 (`Sorting by 'secret' is not allowed.`) |
| `title`로 필터 | 200, 맞는 행만 온다 |
| 없는 컬럼 `nope`으로 필터 | 400 (`Filtering by 'nope' is not allowed.`) |

## Rationale

- 하위 호환: 옵션을 넘기지 않으면 `_parse_query_params`가 하던 일만 한다. 소비처는 패키지를 올려도 코드를 바꾸지 않아도 된다(후보 2·3을 고르지 않은 이유). 이 동작은 `TestListQueryAllowListDefaults`가 고정한다.
- 라우터에 두는 이유: 믿을 수 없는 이름은 클라이언트의 쿼리에서만 온다. 그 쿼리를 읽는 곳이 라우터다(후보 4).
- 둘로 나눈 이유: 정렬과 필터는 여는 까닭이 다르다(후보 5).
- 소비처가 직접 적게 한 이유: 어떤 필드를 열지는 응답 스키마에서 기계적으로 나오지 않는다(후보 3).
- "특정 프로젝트 규칙 하드코딩 지양"(`CLAUDE.md`): 목록의 내용은 소비처가 정하고, 패키지는 비교만 한다.

## Consequences

- **옵션을 넘기지 않은 라우터는 지금처럼 모든 컬럼을 받는다.** 이 결정은 막을 수단을 줄 뿐이고, 기본값을 바꾸지 않는다. 관리자가 아닌 호출자에게 목록을 여는 소비처는 두 옵션을 넘겨야 한다.
- 검사를 받는 것은 `_parse_query_params`를 지난 쿼리뿐이다. 쿼리를 직접 파싱하거나, 클라이언트 입력을 `repository.get_all`에 바로 넘기는 코드는 검사를 받지 않는다.
- 목록에 적은 필드가 저장소의 모델에 실제로 있는지는 확인하지 않는다. 라우터는 DB 모델을 모른다. 없는 필드를 적으면 그 필터는 `BaseRepository`에서 조건 없이 무시된다.
- 옵션을 켜면 형식이 틀린 필터 항목이 400이 된다. 켜기 전에는 저장소로 넘어갔다(`BaseRepository`는 무시한다).
- 연산자(`contains`, `startswith` 등)는 제한하지 않는다. 허용한 필드에는 모든 연산자를 쓸 수 있다.
- 서버가 거는 조건(소유자, 공개 여부)은 `_parse_query_params`가 돌려준 목록에 소비처가 더한다. 허용 목록에 넣지 않는다.

## 재검토 조건

- 기본값을 "아무 필드도 받지 않음"으로 바꿀 때(후보 2). 하위 호환을 깨므로 새 ADR과 메이저 버전이 필요하다. 소비처들이 옵션을 넘기게 된 뒤에 본다.
- 필드마다 쓸 수 있는 연산자를 나눠야 할 때.
- TypeScript·Dart 패키지에 서버 쪽 목록 라우터가 생겨 같은 규칙이 필요할 때.
- 저장소 수준에서도 막아야 하는 호출 경로가 생길 때(후보 4).
