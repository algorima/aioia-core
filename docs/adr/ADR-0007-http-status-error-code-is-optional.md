---
id: ADR-0007
status: Accepted
date: 2026-12-24
scope:
  - typescript/src/errors/exceptions.ts
  - typescript/src/client/BaseApiService.ts
supersedes: []
---

# ADR-0007: `HttpStatusError`의 오류 코드는 `code`이고, 응답에 없으면 비워 둔다

## Context

`HttpStatusError`는 서버가 내려 준 오류 코드를 `errorCode: string`으로 담았다. 두 가지가 어긋나 있었다.

**이름.** 같은 클래스 안에서 이 값을 가리키는 이름이 둘이었다. 필드는 `errorCode`인데 와이어 본문의 키, `toJSON()`의 키, 메서드 `hasCode()`는 모두 `code`다. `errorCode`를 고른 까닭은 #27(클래스를 들인 PR)의 본문과 리뷰에 없다. 이름은 클래스가 생기기 전 소비처(buppy, 2025-07-08)가 오류 보고에 달던 태그 키 `errorCode`에서 왔다.

**없는 값.** 필드가 `string`이라 응답에 코드가 없어도 값을 채워야 했다. `readApiError`는 상태 코드를 보지 않고 `INTERNAL_SERVER_ERROR`를 넣었다(ADR-0001 Consequences: "그 밖의 본문은 … 코드를 `INTERNAL_SERVER_ERROR`로 둔다"). ADR-0001은 왜 이 값인지와 다른 후보를 적지 않았다. 이 값은 Python `extract_error_code_from_exception`의 상태별 기본 코드 표(401·403·404·422·500)에서 표에 없는 상태에 쓰는 마지막 기본값과 같다.

그 결과 서버를 거치지 않은 4xx(프록시가 낸 413, 차단의 403)나 코드 없이 `detail`만 있는 4xx 본문이 `INTERNAL_SERVER_ERROR`를 가진다. "코드를 모른다"가 "서버 내부 오류"로 적힌다.

2026-12-24에 확인한 소비처(buppy, trade-safety, activity-timeblock)에는 `INTERNAL_SERVER_ERROR`와 견줘 분기하는 코드가 없었다. 영향은 오류 보고에 남는 코드 값이었다.

## 후보

1. **코드를 비워 둘 수 있게 한다(`string | undefined`)**
   - 장점: 모르는 것을 모른다고 적는다. `hasCode()`는 그대로 동작한다(없는 코드는 어떤 코드와도 같지 않다).
   - 단점: 필드 타입이 바뀌는 메이저 변경.
2. **Python의 상태별 기본 코드 표를 옮긴다**
   - 장점: 타입이 그대로라 패치로 나간다.
   - 단점: 표에 없는 4xx(409·413·429 등)는 여전히 넣을 값이 없다. 클라이언트가 서버가 보내지 않은 코드를 만든다. 프록시가 낸 403에 `FORBIDDEN`을 붙이면 `hasCode(FORBIDDEN)`으로 분기하는 호출처가 서버 답과 구별하지 못한다.
3. **"모름"을 뜻하는 코드를 공용 목록에 더한다**
   - 장점: 타입이 그대로다.
   - 단점: 공용 오류 코드는 서버가 내려 주는 코드의 목록이고 Python·TypeScript가 같은 목록을 가진다. 서버가 보내지 않는 값을 넣으면 목록의 뜻이 흐려진다.

이름은 `errorCode`를 두는 안과 `code`로 바꾸는 안이 있었다. 타입을 바꾸면 어차피 메이저이고 같은 필드라서 함께 정했다.

## Decision

- 필드 이름은 `code`다. `errorCode`는 두지 않는다(별칭 없음).
- 타입은 `string | undefined`다. 응답 본문에 문자열 코드가 없으면 `undefined`다.
- `readApiError`는 코드를 지어내지 않는다. 예외는 FastAPI 기본 422의 검증 오류 목록 하나이고, 이 본문에는 `VALIDATION_ERROR`를 준다(ADR-0001 그대로).
- `toJSON()`은 코드가 없으면 `code` 키를 뺀다.
- 생성자의 인자 순서(메시지, 코드, 상태 코드)는 그대로다.

## Rationale

- 후보 1을 골랐다. 후보 2와 3은 타입을 지키려고 값을 지어내거나 목록의 뜻을 바꾼다.
- 이름을 `code`로 맞추면 필드, 와이어 키, `toJSON()`, `hasCode()`가 한 이름을 쓴다.
- 메이저 한 번에 같은 필드의 두 변경을 묶으면 소비처가 한 번만 고친다.

## Consequences

- 메이저 변경이다. `error.errorCode`를 읽던 코드는 `error.code`로 바꾸고, 값이 `undefined`일 수 있음을 다룬다.
- 코드 없는 응답에서 `error.code === "INTERNAL_SERVER_ERROR"`에 기대던 코드는 더 이상 참이 아니다. 5xx인지는 `HttpServerError`나 `statusCode`로 가른다.
- `toJSON()`의 결과에 `code`가 없을 수 있다.
- 오류 보고에 코드를 싣던 소비처는 코드 없는 응답에서 값이 비게 된다.
- ADR-0001의 "코드를 `INTERNAL_SERVER_ERROR`로 둔다" 문장은 이 ADR이 대신한다. ADR-0001은 이미 ADR-0004로 대체된 상태라 `status`는 그대로 둔다.
- peer 범위를 `<6.0.0`으로 막아 둔 소비 패키지는 범위를 넓혀야 6.x와 함께 설치된다.

## 재검토 조건

- 호출처가 "코드 없음"을 종류별로 가려야 하게 될 때(예: 프록시 응답과 서버 응답).
