---
id: ADR-0007
status: Accepted
date: 2026-12-23
scope:
  - dart/lib/src/errors/
  - dart/lib/src/http/crud_http_client.dart
  - dart/lib/src/data/crud_api.remote_data_source.dart
supersedes: []
---

# ADR-0007: Dart 패키지는 TypeScript 오류 계층을 옮기되 4xx·5xx는 하위 타입 대신 getter로 가른다

## Context

ADR-0004는 TypeScript의 오류 계층을, ADR-0005는 상태 코드 오류의 이름(`HttpStatusError`)을 정했다. ADR-0005는 Dart 이름을 정하지 않고 "`Error`를 `Exception`으로 옮기면 `HttpStatusException`이 된다"고만 적었다.

TypeScript는 상태 코드 오류를 `HttpClientError`(4xx)와 `HttpServerError`(5xx)로 나눈다. 나눈 까닭은 ADR에 적혀 있지 않다. 2026-12-23에 확인한 소비처에서 이 구분이 하는 일은 둘이다.

1. 5xx만 오류 추적 도구에 보고하는 판정. 웹 소비처의 서버 측 API 클라이언트가 이전 이름(`ServerError`)의 `instanceof`로 가른다.
2. `error.name`이 오류 추적 도구와 분석 이벤트에 남아, 서버 잘못과 요청 잘못이 숫자 없이 갈린다.

Dart로 옮길 때 이 두 쓰임을 확인했다.

- 2026-12-23 모바일 소비처 기준, 요청 실패는 상태 코드와 무관하게 모두 예상된 실패로 처리돼 5xx도 보고되지 않는다. 분석 이벤트에 오류 이름을 싣는 곳도 없다.
- Sentry Dart SDK(8.14.2 `sentry_exception_factory.dart`)는 예외의 `runtimeType`을 타입 이름으로 쓴다. 그러나 5xx만 보고하면 보고되는 상태 코드 오류는 모두 5xx라, 이름이 상태 코드보다 더 알려 주는 것이 없다.
- Dart 3 패턴(`HttpStatusException(statusCode: >= 500)`)으로 하위 타입 없이 범위를 가를 수 있다(Dart 3.10.9 `dart run`으로 확인).
- Dart HTTP 라이브러리는 상태 코드 오류를 클래스 하나로 둔다(dio `DioException`의 `badResponse`, Google API 클라이언트 `DetailedApiRequestError`). `package:http`는 상태 코드로 예외를 던지지 않고, `ClientException`은 전송 실패를 뜻한다. Sentry SDK(JavaScript·Dart)는 실패한 요청을 이름 하나로 보고하고, 보고 범위는 상태 코드 범위(기본 500–599)로 정한다.

상태 코드의 경계도 확인했다.

- TypeScript `readApiError`는 500 이상을 `HttpServerError`, 나머지를 모두 `HttpClientError`로 만든다. 0·1xx·3xx도 "요청 잘못"으로 분류된다.
- Dart SDK의 `HttpClient`는 GET·HEAD의 리다이렉트만 자동으로 따른다(POST는 303만). dio의 IO 어댑터도 이 설정을 넘기므로 POST·PATCH·DELETE의 307·308은 오류로 올라온다.
- 이전 초안은 상태 코드가 없으면 0을 넣었다. dio의 `Response.statusCode`가 null인 경우는 응답을 코드에서 직접 만든 경우뿐이다.

## 후보

1. **TypeScript처럼 `HttpClientException`·`HttpServerException` 하위 타입을 둔다**
   - 장점: 두 언어의 이름 대응에 예외가 없다.
   - 단점: Dart 쪽에서 두 까닭을 쓰는 곳이 없다. 이름만 주고 읽게 한 시험에서 `HttpClientException`이 `dart:io` `HttpClient`의 전송 실패로 읽혔다(맥락 없는 에이전트 1명). 한번 두면 빼는 것은 깨지는 변경이다.
2. **`HttpStatusException` 하나에 `isClientError`·`isServerError` getter를 둔다**
   - 장점: 이름 충돌을 따질 필요가 없다. 하위 타입은 필요해지면 깨지지 않게 더할 수 있다.
   - 단점: 두 언어의 이름 대응에 예외가 하나 생긴다. `on` 절로 5xx만 잡을 수 없다.
3. **두 언어 모두 오독이 적은 이름(`Http4xx…` 등)으로 바꾼다**
   - 장점: 이름이 범위를 말한다.
   - 단점: TypeScript 메이저 변경. 4.0.0·5.0.0에 이은 세 번째 이름 변경이다.

## Decision

후보 2를 고른다.

- 이름은 TypeScript에서 `Error`를 `Exception`으로 옮긴다: `RequestFailedException`(sealed 뿌리), `HttpStatusException`, `NetworkException`. `ResponseContractError`는 `Error`를 상속하고 뿌리 밖에 둔다(ADR-0004).
- `HttpStatusException`의 필드는 Dart 관례를 따라 `statusCode`·`code`·`message`다. 서버 응답 본문의 `detail`은 `message`로 읽는다. `code`·`message`는 본문에 없거나, 문자열이 아니거나, 빈 문자열이면 null이다.
- 4xx·5xx는 `HttpStatusException.isClientError`(400–499)·`isServerError`(500–599)로 가른다.
- 둘 다 아닌 상태(1xx, 3xx, 600 이상)는 하위 분류 없이 `HttpStatusException`이다. 4xx와 달리 요청 잘못이 아니다.
- 어떤 요청 실패를 보고할지는 패키지가 아니라 앱이 정한다(ADR-0004). 패키지는 앱이 가를 수 있도록 상태 코드와 getter를 준다.
- 응답 객체는 있는데 상태 코드가 없으면 `CrudHttpClient` 구현체가 자기 보고 수단으로 `ResponseContractError`를 보고하고 던진다. `HttpStatusException.statusCode`는 null도 0도 아닌 실제 상태 코드다. 같은 결함을 `StateError`로 던지는 길도 있지만, 응답을 받는 경로의 결함은 ADR-0004대로 `ResponseContractError` 한 타입으로 모아 앱이 한 곳에서 가르고 보고하게 한다.

## Rationale

- 하위 타입은 나중에 더해도 `on HttpStatusException`을 쓰는 코드가 깨지지 않지만, 지금 두었다가 빼면 깨진다. 쓰는 곳이 없는 지금은 되돌릴 수 있는 쪽을 고른다.
- 5xx만 보고하는 정책은 상태 코드 범위로 표현할 수 있고, 선례(Sentry SDK)도 그렇게 한다.
- 필드 이름: Dart에서 상태 코드는 `statusCode`(`dart:io`, `package:http` `BaseResponse`, dio `Response`), 예외 메시지는 `message`(SDK `FormatException`·`StateError`, `package:http` `ClientException`, dio `DioException`), 오류 코드는 `code`(Flutter `PlatformException`)다. 서버 응답 필드 이름(`status`·`detail`)을 그대로 쓰는 안과 TypeScript 이름(`errorCode`)을 쓰는 안은 고르지 않았다. 상태 코드를 `status`로 두는 곳은 Google API 클라이언트 `DetailedApiRequestError`가 있지만, 위 대표 라이브러리 다수는 `statusCode`다. dio와 Google API 클라이언트도 `message`를 null일 수 있게 둔다.
- 0은 HTTP 상태가 아닌데 범위 비교에 조용히 걸린다. 상태 코드가 없는 응답은 서버가 아니라 코드의 결함이므로 결함으로 드러낸다.

## Consequences

- 두 언어의 이름 대응에서 TypeScript `HttpServerError`는 `isServerError`에, `HttpClientError`는 `isClientError`에 대응한다. 다만 범위가 다르다. TypeScript는 500 이상을 `HttpServerError`, 그 밖을 모두 `HttpClientError`로 만들고, Dart는 500–599와 400–499만 가른다(아래 TypeScript 경계 항목).
- 필드는 TypeScript와 `statusCode`·`message`가 같고 `code`(TypeScript `errorCode`)만 다르다. 빈 값의 처리는 다르다. TypeScript는 코드가 없으면 `INTERNAL_SERVER_ERROR`, 메시지가 없으면 상태 줄로 채우고, Dart는 null로 둔다.
- 앱은 보고 정책을 상태 코드로 표현한다. 예: 5xx만 보고하면 `isServerError`, 요청 잘못이 아닌 상태 코드 오류를 모두 보고하면 `!isClientError`.
- `CrudHttpClient` 구현체는 상태 코드가 없는 응답을 직접 걸러야 한다. 패키지는 이를 강제하지 못한다.
- TypeScript가 500 미만을 모두 `HttpClientError`로 분류하는 경계는 이 ADR이 바꾸지 않는다. 고치면 `instanceof HttpClientError`의 범위가 바뀐다.

## 재검토 조건

- Dart 소비처가 5xx를 `on` 절로 따로 잡거나, 분석 이벤트에 오류 이름을 실어 서버 잘못과 요청 잘못을 가르게 될 때. 그때 `HttpStatusException` 아래에 하위 타입을 더한다.
- TypeScript의 상태 코드 경계를 고칠 때. 그때 두 언어의 경계 규칙을 함께 맞춘다.
