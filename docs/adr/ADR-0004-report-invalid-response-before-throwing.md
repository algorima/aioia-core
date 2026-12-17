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

# ADR-0004: 라이브러리는 계약 위반을 던지기 전에 모두 보고하고, 호출처는 `ApiRequestError`를 예상된 실패로 처리한다

## Context

ADR-0001은 요청 실패를 모두 `ApiRequestError` 아래에 두고(`ApiError`, `NetworkError`, `InvalidResponseError`), 호출처 규칙을 "`ApiRequestError`면 실패로 처리, 아니면 버그로 다시 던짐"으로 정했다.

`InvalidResponseError`(본문 파싱 실패, 스키마 검증 실패)는 같은 조직이 운영하는 백엔드와 클라이언트 중 한쪽의 결함이다. 결함을 잡아서 처리하면 버그가 숨는다는 것이 이 규칙의 약점으로 보였다.

- Eric Lippert는 피할 수 있었던 예외를 "bugs in your code"로 보고 "You should not catch them; doing so is hiding a bug in your code"라고 쓴다([Vexing exceptions](https://ericlippert.com/2008/09/10/vexing-exceptions/)).
- RFC 9413: "Tolerating unexpected input instead conceals problems, making it harder, if not impossible, to fix them later."([RFC 9413](https://www.rfc-editor.org/rfc/rfc9413.txt))

실제로 소비처 buppy는 `@aioia/core` 3.x로 올리는 PR(buppy#1692)에서 앱에 `ApiError || NetworkError` 판별 함수를 두고 `InvalidResponseError`는 다시 던지게 했고, 한 호출처만 `ApiRequestError`로 잡아 분류가 갈렸다.

그런데 잡지 말라는 이유는 버그가 숨기 때문이다. 숨는지는 처리가 아니라 보고가 정한다. 확인해 보니 스키마 검증 실패는 `BaseCrudRepository.validateResponse`가 던지기 전에 `errorReporter`로 보고하지만, `BaseApiService.request`의 JSON 파싱 실패는 보고하지 않았다. 그 경로만 잡는 순간 버그가 묻힌다.

또 계약 위반은 실행 중에 프로세스 밖에서 들어오므로 호출처가 코드로 막을 수 없다. 사용자에게 할 수 있는 일은 `ApiError`를 받았을 때와 같은 "실패했다"는 안내뿐이다. 다시 던지면 사용자는 오류 화면을 보고, 이미 보고된 사건이 한 번 더 보고된다.

## 후보

1. **`InvalidResponseError`를 `ApiRequestError` 밖으로 옮긴다**
   - 장점: 버그는 계층 밖이라는 분류가 타입에 드러난다.
   - 단점: `instanceof ApiRequestError`의 뜻이 컴파일 오류 없이 바뀌는 메이저 변경이다. peer 범위를 건 소비 라이브러리(trade-safety `<4.0.0`)를 다시 배포해야 한다. 사이트맵처럼 원인과 무관하게 화면을 살려야 하는 호출처는 어차피 잡아야 해서 얻는 것이 적다.
2. **라이브러리가 "예상된 실패" 판별 함수(`ApiError || NetworkError`)를 제공한다**
   - 장점: 호환을 지키며 판별을 한 곳에 둔다.
   - 단점: 계약 위반을 다시 던지게 해 오류 화면과 중복 보고를 만든다. 보고 누락이라는 실제 빈틈은 그대로다.
3. **`ApiRequestError`와 `ApiError`·`NetworkError` 사이에 중간 클래스를 끼운다**
   - 장점: 호환을 지키며 후보 2를 타입으로 표현한다.
   - 단점: 후보 2와 같은 단점에, 계층이 한 단계 깊어진다.
4. **계층과 호출처 규칙은 그대로 두고, 라이브러리가 `InvalidResponseError`를 던지는 모든 경로에서 먼저 보고한다**
   - 장점: patch 수준 변경이다. "잡아도 숨지 않는다"는 전제가 실제로 성립해 ADR-0001의 한 줄 규칙이 맞게 된다.
   - 단점: `errorReporter`를 넘기지 않은 하위 클래스에서는 보고가 없다.

## Decision

후보 4를 고른다.

- `InvalidResponseError`를 던지는 라이브러리 경로는 모두 던지기 전에 `errorReporter.captureException`으로 보고한다. 지금 경로는 `BaseApiService.request`의 JSON 파싱 실패(`errorType: invalid_json_response`)와 `BaseCrudRepository.validateResponse`의 스키마 검증 실패(`errorType: zod_validation_failure`)다.
- 호출처 규칙은 ADR-0001 그대로다. `ApiRequestError`면 예상된 실패로 처리(사용자 안내, 대체값)하고, 아니면 버그로 다시 던진다.
- 계층과 ADR-0001의 나머지 결정(`request`의 감싸기, 기본 `handleError`와 `readApiError`, 하위 클래스가 `ApiRequestError` 하위 타입을 던질 의무)은 바꾸지 않고 이 ADR이 이어받는다. 근거와 마이그레이션은 ADR-0001에 있다.

## Rationale

- 버그를 잡지 말라는 원칙(Lippert, RFC 9413)이 지키려는 것은 문제가 드러나는 것이다. 이는 보고로 지켜지고, 사용자에게 오류 화면을 보이는 것으로 지켜지지 않는다. "어떻게 처리하나(안내)"와 "누가 알아야 하나(보고)"를 나누면 두 축이 각자 한 곳에서 정해진다.
- 후보 2·3은 분류를 하나 더 만들지만 실제 빈틈(보고 누락)을 메우지 않는다. 후보 1은 같은 목적에 메이저 비용을 든다.

## Consequences

- `BaseApiService.request`가 JSON 파싱 실패를 보고한다(patch). 하위 클래스가 이미 같은 실패를 따로 보고하고 있었다면 중복이 생길 수 있다.
- 하위 클래스는 `errorReporter`를 넘겨야 계약 위반이 드러난다. 넘기지 않으면 보고가 없고, 그 하위 클래스에서는 이 결정의 전제가 성립하지 않는다.
- 소비처: 앱의 `ApiError || NetworkError` 판별은 `instanceof ApiRequestError`로 통일한다. 원인과 무관하게 화면을 살려야 하는 호출처(예: 사이트맵)는 `ApiRequestError`가 아닌 오류를 직접 보고한 뒤 대체값을 돌려준다.
- 보고 정책 전반(어떤 `ApiError`·`NetworkError`를 보고할지)은 여전히 하위 클래스가 정한다. 이 결정이 라이브러리로 올린 것은 계약 위반 보고뿐이다.

## 재검토 조건

- `InvalidResponseError`를 던지는 새 경로가 생길 때. 같은 PR에서 보고를 붙인다.
- 서드파티 API를 부르는 소비처가 생길 때. 그때 계약 위반은 결함이 아니라 외부 현실에 가깝다.
- ADR-0001의 재검토 조건(보고 정책을 라이브러리로 올릴 때 등)이 생길 때.
