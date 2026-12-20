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

# ADR-0004: 응답 계약 위반은 `RequestFailedError` 밖의 버그로 던지고, 라이브러리가 던지기 전에 보고한다

## Context

이 ADR은 클래스 이름도 바꾼다. ADR-0001과 3.x는 옛 이름을 쓰고, 이 ADR은 새 이름만 쓴다.

| 옛 이름 | 새 이름 | 이름을 바꾼 이유 |
|---|---|---|
| `ApiRequestError` | `RequestFailedError` | 뿌리가 상태 오류도 품는다. httpx의 `RequestError`(무응답만)와 got의 `RequestError`(상태 오류 포함)가 갈려 겹치지 않는 이름을 골랐다 |
| `ApiError` | `HttpError` | 이름만 보면 뿌리로 읽혔다. ky·got의 `HTTPError`와 같은 뜻 |
| `ClientError`, `ServerError` | `HttpClientError`, `HttpServerError` | SDK의 클라이언트 오류·서버 측 오류와 구별 |
| `NetworkError` | `NetworkError` | 그대로. 타임아웃을 포함하고 호출자 취소는 감싸지 않는다는 점을 JSDoc에 적었다 |
| `InvalidResponseError` | `ResponseContractError` | 뿌리 밖의 개발 결함임이 이름에서 더 드러나게 했다. 이름만으로 뿌리 밖을 읽게 되지는 않으므로 JSDoc 첫 줄에 적는다 |

ADR-0001은 요청 실패를 모두 `RequestFailedError` 아래에 두었다(`HttpError`, `NetworkError`, `ResponseContractError`). 호출처 규칙은 "`RequestFailedError`면 실패로 처리, 아니면 버그로 다시 던짐"이었다.

`ResponseContractError`(본문 JSON 파싱 실패, 스키마 검증 실패)는 같은 조직이 운영하는 백엔드와 클라이언트 중 한쪽의 결함이다. 결함을 잡아서 처리하면 버그가 숨는다.

- Eric Lippert는 피할 수 있었던 예외를 "bugs in your code"로 보고 "You should not catch them; doing so is hiding a bug in your code"라고 쓴다([Vexing exceptions](https://ericlippert.com/2008/09/10/vexing-exceptions/)).
- RFC 9413: "Tolerating unexpected input instead conceals problems, making it harder, if not impossible, to fix them later."([RFC 9413](https://www.rfc-editor.org/rfc/rfc9413.txt))

ADR-0001 아래에서 버그가 숨지 않는 길은 라이브러리의 보고뿐이었다. 그런데 보고에는 빈틈이 둘 있었다.

- `BaseApiService.request`는 JSON 파싱 실패를 보고하지 않았다(스키마 검증 실패는 `BaseCrudRepository.validateResponse`가 보고).
- 보고는 하위 클래스가 생성자에 `errorReporter`를 넘길 때만 일어난다. 2026-12-17 로컬 체크아웃 기준으로 fancall·aidol·trade-safety의 `ApiService`는 넘기지 않는다. 이 하위 클래스를 쓰는 호출처가 ADR-0001 규칙대로 잡으면 계약 위반은 보고 없이 묻힌다.

소비처 buppy는 3.x로 올리는 PR(buppy#1692)에서 앱에 `HttpError || NetworkError` 판별 함수를 따로 두고, 한 호출처만 `RequestFailedError`로 잡아 분류가 갈렸다.

## 후보

1. **계층과 규칙은 그대로 두고, 라이브러리가 모든 계약 위반을 던지기 전에 보고한다**
   - 장점: 하위 호환(patch).
   - 단점: `errorReporter`를 넘기지 않은 하위 클래스에서는 기본 경로에서 계약 위반이 묻힌다. 실수의 결과가 "조용히 묻힘"이다.
2. **라이브러리가 "예상된 실패" 판별 함수(`HttpError || NetworkError`)를 제공한다**
   - 장점: 하위 호환, 판별이 한 곳.
   - 단점: `instanceof RequestFailedError`로 잡는 길이 열려 있어 실수를 막지 못한다. 보고 빈틈도 그대로다.
3. **`RequestFailedError`와 `HttpError`·`NetworkError` 사이에 중간 클래스를 끼운다**
   - 장점: 하위 호환, 후보 2를 타입으로 표현.
   - 단점: 후보 2와 같고 계층이 깊어진다.
4. **`ResponseContractError`를 `RequestFailedError` 밖으로 옮기기만 한다**
   - 장점: 기본 경로에서 계약 위반이 다시 던져져 앱 전역 처리(오류 추적 도구의 전역 핸들러, error boundary)에서 보고된다. `errorReporter` 연결과 무관하다.
   - 단점: 메이저 변경. 원인과 무관하게 화면을 살려야 하는 호출처(예: 사이트맵)가 `ResponseContractError`를 잡으면 보고 책임도 그 호출처가 진다.
5. **후보 4와 1을 함께 한다**
   - 장점: 기본 경로는 후보 4처럼 드러나고, 대체 화면을 고른 호출처도 `errorReporter`가 연결돼 있으면 보고된다.
   - 단점: 메이저 변경. 연결된 서비스에서 다시 던지면 라이브러리와 전역 핸들러가 같은 예외를 받는다.

## Decision

후보 5를 고른다.

- `ResponseContractError`는 `Error`를 바로 상속한다. `RequestFailedError`는 예상된 요청 실패(`HttpError`, `NetworkError`)의 뿌리다.
- `ResponseContractError`를 던지는 라이브러리 경로는 모두 던지기 전에, **던질 그 객체**를 `errorReporter.captureException`으로 보고한다.
  - `BaseApiService.request`의 JSON 파싱 실패(`errorType: invalid_json_response`)
  - `BaseCrudRepository.validateResponse`의 스키마 검증 실패(`errorType: zod_validation_failure`). `ZodError`는 `cause`에 남는다.
- 호출처 규칙: `RequestFailedError`면 실패로 처리하고, 아니면 다시 던진다. 계약 위반에도 대체 화면이 필요한 호출처만 `ResponseContractError`를 따로 잡는다. 그 서비스에 `errorReporter`가 없으면 그 호출처가 보고한다.
- ADR-0001의 나머지 결정(`request`의 감싸기, 기본 `handleError`와 `readApiError`, 하위 클래스가 오류 응답에 `RequestFailedError` 하위 타입을 던질 의무)은 바꾸지 않고 이 ADR이 이어받는다. 근거는 ADR-0001에 있다.

## Rationale

- 버그를 잡지 말라는 원칙이 지키려는 것은 문제가 드러나는 것이다. 후보 1은 드러남을 하위 클래스의 연결 설정에 맡기고, 후보 4·5는 타입이 기본값으로 보장한다. 소비처가 실수했을 때 후보 1은 버그가 묻히고 후보 5는 오류 화면이 나온다.
- 후보 4만 하면 대체 화면을 고른 호출처가 보고를 직접 챙겨야 한다. 라이브러리 보고를 함께 두면 그 부담이 연결된 서비스에서는 사라진다.
- 중복 보고: Sentry JavaScript SDK(7.113.0 `packages/core/src/baseclient.ts`의 `captureException`, `packages/utils/src/misc.ts`의 `checkOrSetAlreadyCaught`)는 이미 보고한 같은 객체를 다시 보내지 않는다. 그래서 던질 객체를 보고하면 다시 던져도 한 번만 남는다. 스키마 검증 경로가 `ZodError` 대신 `ResponseContractError`를 보고하게 바꾼 이유다.
- 비용: 3.x의 오류 클래스를 코드에서 쓰는 소비처가 없는 지금(2026-12-17, 로컬 체크아웃 기준)이 메이저를 올리기 가장 싸다. trade-safety는 3.0.1을 고정하지만 이 클래스들을 쓰지 않는다. 그 앱의 운영 배포 여부는 확인하지 않았다. peer 범위 `<4.0.0`을 건 trade-safety는 다시 배포해야 한다.

## Consequences

하위 호환을 깨는 점:

- `ResponseContractError`가 더는 `RequestFailedError`가 아니다. `instanceof RequestFailedError`로 잡던 호출처는 컴파일 오류 없이 계약 위반을 다시 던지게 된다. 대체 화면이 필요한 호출처는 `ResponseContractError`도 잡아야 한다.
- 스키마 검증 실패 보고의 예외 객체가 `ZodError`에서 `ResponseContractError`로 바뀐다. 태그 `errorType: zod_validation_failure`와 `extra.rawData`는 그대로다. 오류 이름으로 거르던 알림·필터는 태그로 바꾼다.

그 밖:

- 하위 클래스는 `errorReporter`를 넘기는 것이 권장된다. 넘기지 않아도 기본 경로는 전역 처리에서 보고된다.
- Sentry 외의 오류 추적 도구는 같은 객체 중복을 막지 않을 수 있다.
- 보고 정책 전반(어떤 `HttpError`·`NetworkError`를 보고할지)은 여전히 하위 클래스가 정한다.

## 재검토 조건

- `ResponseContractError`를 던지는 새 경로가 생길 때. 같은 PR에서 던질 객체를 보고한다.
- 서드파티 API를 부르는 소비처가 생길 때. 그때 계약 위반은 결함이 아니라 외부 현실에 가깝다.
- ADR-0001의 재검토 조건(보고 정책을 라이브러리로 올릴 때 등)이 생길 때.
