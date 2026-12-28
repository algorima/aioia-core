---
id: ADR-0010
status: Accepted
date: 2026-12-28
scope:
  - python/aioia_core/fastapi/base_crud_router.py
supersedes: []
---

# ADR-0010: 클라이언트가 거르고 정렬할 수 있는 필드는 부르는 쪽이 반드시 선언한다

## Context

`BaseCrudRouter._parse_query_params`는 클라이언트의 `filters`와 `sort`를 파싱해 돌려주고, 하위 클래스는 그 값을 `BaseRepository.get_all`에 넘긴다. `get_all`은 `getattr(self.db_model, field)`로 모델의 어떤 컬럼이든 거르고 정렬한다.

이 패키지가 직접 등록하는 목록 라우트는 관리자 전용이다. 그런데 소비처는 목록 라우트를 오버라이드해 일반 사용자에게 열고 같은 파서를 부른다. 이때 응답 모델에서 뺀 컬럼도 결과 수와 순서로 드러난다. 필드를 제한하지 않아도 아무 신호가 없으므로, 소비처가 라우트마다 스스로 떠올려야 하고 빠뜨리면 열린 채로 배포된다.

## 후보

1. **`_parse_query_params`에 기본값 없는 키워드 인자 `allowed_fields`를 둔다.**
   - 장점: 빠뜨리면 타입 검사에서 드러나고, 그대로 실행돼도 쿼리가 나가지 않는다.
   - 단점: 하위 호환을 깬다. 이 메서드를 부르는 모든 곳을 고쳐야 한다.
2. **같은 인자를 두되 기본값은 "아무 필드도 허용하지 않음"으로 한다.**
   - 장점: 호출부를 고치지 않아도 필터 없는 요청은 동작한다.
   - 단점: 이것도 하위 호환을 깨는데, 필터를 보낸 요청이 400을 받고서야 알 수 있다.
3. **기본값은 전부 허용으로 두고 경고만 낸다.**
   - 장점: 하위 호환을 지킨다.
   - 단점: 경고를 놓치면 지금과 같다.
4. **`BaseRepository.get_all`에서 막는다.**
   - 장점: 라우터 밖의 진입점도 덮는다.
   - 단점: 저장소는 클라이언트가 보낸 조건과 서버가 더한 조건(소유자, 공개 여부)을 구분할 수 없다. 서버 조건은 감춘 컬럼을 쓰는 것이 정상이다.
5. **응답 모델의 필드에서 허용 목록을 끌어낸다.**
   - 장점: 선언이 필요 없다.
   - 단점: 응답에 있는 필드를 걸러도 되는지는 별개의 결정이다(인덱스 없는 컬럼, 역할마다 가리는 필드). 응답에 필드를 더하는 변경이 조용히 필터도 연다.

## Decision

후보 1을 고른다.

- `allowed_fields`는 snake_case 필드 이름의 집합이다. 클라이언트의 필드는 snake_case로 바꾼 뒤 비교한다.
- `and`/`or` 그룹 안의 필드도 깊이와 상관없이 검사한다. 필드 이름을 읽을 수 없는 조건도 거부한다.
- 어긋나면 `400`, `code=INVALID_QUERY_PARAMS`다. 조용히 무시하지 않는다.
- 빈 집합은 아무 필드도 허용하지 않는다.
- 모든 컬럼을 열려면 `ANY_QUERY_FIELD`를 넘긴다. 이 패키지의 관리자 전용 목록 라우트가 이 값을 쓴다.

## Rationale

- 빠뜨리는 실수가 보이지 않는 것이 문제이므로, 빠뜨릴 수 없는 형태를 고른다. 후보 2와 3은 실행 중에야 드러나거나 드러나지 않는다.
- 경고 기간(후보 3)을 두지 않는 이유: 유의적 버전의 메이저를 올리므로 `^4`로 고정한 소비처는 스스로 올리기 전까지 영향을 받지 않는다.
- `None` 대신 `ANY_QUERY_FIELD`를 쓰는 이유: `None`은 "제한 없음"과 "허용 없음" 어느 쪽으로도 읽힌다. 이름이 있으면 전체를 연 곳을 검색해 찾을 수 있다.
- 무시하지 않고 거부하는 이유: 무시하면 거르지 않은 결과가 정상 응답처럼 나간다.

## Consequences

- **하위 호환을 깬다.** `_parse_query_params`를 부르는 하위 클래스는 `allowed_fields`를 넘겨야 한다.

  ```python
  # 이전
  sort, filters = self._parse_query_params(sort_param, filters_param)

  # 이후: 일반 사용자에게 연 목록
  sort, filters = self._parse_query_params(
      sort_param, filters_param, allowed_fields=frozenset({"name", "created_at"})
  )

  # 이후: 모든 컬럼을 봐도 되는 사용자만 부르는 목록
  sort, filters = self._parse_query_params(
      sort_param, filters_param, allowed_fields=ANY_QUERY_FIELD
  )
  ```

- 목록 라우트를 오버라이드하지 않은 소비처는 바꿀 것이 없다. 관리자 목록의 동작은 그대로다.
- 서버가 더하는 조건은 파싱한 뒤에 붙인다. 이 검사를 받지 않는다.
- 이 결정은 `_parse_query_params`를 지나는 요청만 덮는다. 소비처가 `BaseRepository.get_all`을 다른 진입점(직접 만든 라우트, MCP 도구 등)에서 부르면 그곳에서 따로 검사해야 한다.

## 재검토 조건

- `_parse_query_params` 밖에서 클라이언트 필터를 받는 진입점이 늘어, 검사를 라우터에서 떼어 공개 함수로 제공해야 할 때.
- 필드마다 허용할 연산자까지 제한해야 할 때.
