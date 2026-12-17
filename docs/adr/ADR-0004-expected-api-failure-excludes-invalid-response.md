---
id: ADR-0004
status: Accepted
date: 2026-12-17
scope:
  - typescript/src/errors/exceptions.ts
  - typescript/src/client/BaseApiService.ts
  - typescript/src/repositories/BaseCrudRepository.ts
supersedes:
  - ADR-0001
---

# ADR-0004: "예상된 API 실패"는 HTTP 오류 응답과 응답 없음뿐이고, 라이브러리가 판별 함수로 제공한다

## Context

ADR-0001은 요청 실패를 모두 `ApiRequestError` 아래에 두었다. `ApiError`(HTTP 오류 응답, `ClientError`·`ServerError`), `NetworkError`(응답 없음), `InvalidResponseError`(응답은 왔으나 계약 위반)가 그 하위 타입이다. 그리고 호출처 규칙을 "`ApiRequestError`면 실패로 처리, 아니면 버그로 다시 던짐"으로 정했다.

이 규칙은 실패가 **어디서 났는가**(요청 경로)로 가르고, 소비처의 오류 처리 원칙은 **처리할 수 있는가**로 가른다. buppy `CLAUDE.md` "오류 처리"는 API 실패를 사용자에게 안내하고, 버그는 잡지 않고 다시 던져 Sentry에 보고하게 한다. 계약 위반(본문 파싱 실패, 스키마 검증 실패)은 정상 동작 중에 일어날 일이 아니라 서버나 클라이언트의 버그다. 그래서 ADR-0001의 규칙을 그대로 따르면 버그가 사용자 안내로 삼켜진다.

실제로 buppy가 `@aioia/core` 3.x로 올리는 PR(buppy#1692)에서 충전 쿨다운 읽기가 ADR-0001대로 `instanceof ApiRequestError`로 잡아 `InvalidResponseError`까지 삼키고 있었다. 다른 호출처는 `ApiError || NetworkError` 판별 함수를 앱에 따로 두어, 같은 분류가 호출처마다 달라졌다.

같은 구분을 하는 외부 기준:

- Next.js 공식 문서는 오류를 정상 동작 중 일어나는 "expected errors"(폼 검증 실패, 실패한 요청)와 버그인 "uncaught exceptions"로 나누고, 버그는 던져서 error boundary가 받게 한다([Error Handling](https://nextjs.org/docs/app/getting-started/error-handling)).
- Joe Duffy는 버그와 복구 가능한 오류를 같은 장치로 다루는 것을 잘못으로 보고 둘을 나눈다([The Error Model](https://joeduffyblog.com/2016/02/07/the-error-model/), "Bugs Aren't Recoverable Errors!").

## 후보

1. **`InvalidResponseError`를 `ApiRequestError` 밖으로 옮긴다**
   - 장점: ADR-0001의 한 줄 규칙이 그대로 맞게 된다.
   - 단점: 클래스 계층이 바뀌어 하위 호환이 깨진다. "요청에서 난 실패를 모두 받는다"는 계층의 쓰임(로그·보고에서 요청 실패를 묶기)을 잃는다.
2. **계층은 그대로 두고, "예상된 실패" 판별 함수를 라이브러리가 제공한다**
   - 장점: 계층과 타입이 바뀌지 않는다. 판별이 한 곳에 있어 호출처마다 달라지지 않는다.
   - 단점: 호출처가 `instanceof` 대신 함수를 불러야 한다. 이름 하나가 공개 API에 는다.
3. **규칙만 문서로 고치고 판별은 소비처가 각자 둔다**
   - 장점: 라이브러리 코드 변경이 없다.
   - 단점: ADR-0001이 후보 4를 버린 이유와 같다. 모든 소비처가 같은 판별을 반복하고, 실제로 어긋났다.

## Decision

후보 2를 고른다. 예외 계층은 ADR-0001 그대로다. "예상된 API 실패"는 `ApiError`와 `NetworkError`뿐이고, 라이브러리가 `isExpectedApiFailure(error)`로 판별한다. 호출처 규칙은 "`isExpectedApiFailure`면 실패로 처리, 아니면 버그로 다시 던짐"이다. `InvalidResponseError`와 `ApiRequestError` 자체 인스턴스는 버그로 다시 던진다.

ADR-0001의 나머지 결정(계층, `request`의 감싸기, 기본 `handleError`와 `readApiError`, 하위 클래스가 `ApiRequestError` 하위 타입을 던질 의무, `validateResponse`의 `InvalidResponseError`)은 바꾸지 않고 이 ADR이 이어받는다. 그 결정의 근거와 마이그레이션은 ADR-0001에 있다.

## Rationale

- 계층을 바꾸지 않아 하위 호환을 깨지 않는 후보는 2·3이고, 그중 판별을 한 곳에 두는 것은 2뿐이다.
- `ApiRequestError`는 "요청에서 난 실패"를 묶는 데 계속 쓸모가 있다. "처리할 수 있는 실패"라는 다른 축은 계층이 아니라 함수로 표현한다.

## Consequences

- 공개 API에 `isExpectedApiFailure`가 는다(minor). 타입 가드라 `true` 분기에서 `ApiError | NetworkError`로 좁혀진다.
- `ApiRequestError`의 문서 주석에서 "`ApiRequestError`면 예상된 실패" 예시를 지우고 이 함수를 가리킨다.
- 하위 클래스가 `handleError`에서 `ApiRequestError` 하위 타입을 던져야 한다는 ADR-0001의 규칙은 그대로다. 오류 응답은 `ClientError`·`ServerError`(즉 `ApiError`)로 던져야 이 함수가 예상된 실패로 판별한다.
- 소비처: buppy `frontend/src/aidol/lib/apiError.ts`의 같은 이름 함수는 이 함수로 바꾸고 지운다.
- 보고 정책은 여전히 이 결정에 넣지 않는다(ADR-0001과 같다).

## 재검토 조건

- "예상된 실패"에 새 타입을 넣어야 할 때(예: 호출처가 처리할 수 있는 새 요청 실패 종류).
- ADR-0001의 재검토 조건(보고 정책을 라이브러리로 올릴 때 등)이 생길 때. 이 ADR이 그 결정을 이어받았으므로 여기서 다시 본다.
