---
id: ADR-0006
status: Accepted
date: 2026-12-23
scope:
  - typescript/src/client/BaseApiService.ts
supersedes: []
---

# ADR-0006: 4xx도 5xx도 아닌 오류 응답은 하위 클래스 없이 `HttpStatusError`로 던진다

## Context

ADR-0001은 `BaseApiService`의 기본 `handleError`를 "5xx는 `ServerError`, 그 밖은 `ClientError`"로 정했다. ADR-0004와 ADR-0005는 이름만 바꿨고(`HttpServerError`, `HttpClientError`, 부모 `HttpStatusError`) 이 경계는 그대로 두었다. 5.0.0의 `readApiError`는 `response.status >= 500`이면 `HttpServerError`, 아니면 `HttpClientError`를 만든다.

`request`는 `res.ok`가 거짓인 응답을 모두 `handleError`로 넘긴다. `ok`는 상태가 200~299일 때만 참이므로([Fetch Standard, Response `ok`](https://fetch.spec.whatwg.org/#dom-response-ok)), 따라가지 않은 3xx처럼 4xx가 아닌 응답도 이 경로로 온다. 그 응답이 `HttpClientError`가 된다.

`HttpClientError`의 문서 주석은 "Client error (4xx status codes)"다. 이름과 주석은 4xx를 말하는데 실제 뜻은 "5xx가 아닌 나머지"였다. 600 이상인 상태도 같은 식으로 `HttpServerError`가 됐다.

## 후보

1. **그대로 둔다**
   - 장점: 바뀌는 것이 없다.
   - 단점: `instanceof HttpClientError`가 4xx를 뜻하지 않는다. 다른 언어로 옮길 때 틀린 경계를 같이 옮기거나, 언어마다 같은 응답이 다른 타입이 된다.
2. **범위를 정확히 자르고 나머지는 `HttpStatusError`로 던진다**
   - 장점: 하위 클래스 이름이 상태 범위와 일치한다. 나머지도 `HttpStatusError`이자 `RequestFailedError`라서 "`RequestFailedError`면 실패로 처리"하는 호출처 규칙(ADR-0004)은 그대로 성립한다.
   - 단점: 4xx·5xx 밖의 응답을 `instanceof HttpClientError`나 `HttpServerError`로 잡던 코드는 더 이상 잡지 못한다.
3. **나머지 범위마다 하위 클래스를 더한다**(예: 3xx용)
   - 장점: 모든 응답이 하위 클래스를 가진다.
   - 단점: 쓰는 곳이 확인되지 않은 공개 클래스가 는다.

## Decision

- `readApiError`는 500~599를 `HttpServerError`로, 400~499를 `HttpClientError`로, 그 밖의 상태를 `HttpStatusError`로 만든다.
- 그 밖의 상태에서 `error.name`은 `"HttpStatusError"`다.
- 메시지와 오류 코드를 읽는 방식은 바뀌지 않는다.

## Rationale

- 후보 2를 골랐다. 이름과 주석이 말하는 범위에 동작을 맞추는 가장 작은 변경이다.
- 후보 3의 새 클래스는 필요가 확인되지 않았다. 필요해지면 `HttpStatusError` 아래에 더할 수 있고, 그때도 `HttpStatusError`로 잡던 코드는 그대로 돈다.
- 2026-12-23에 확인한 소비처(buppy, trade-safety, activity-timeblock) 가운데 이 차이에 기대는 코드는 없었다. buppy는 `HttpClientError`를 오류 코드와 함께만 확인하고, `HttpServerError`는 보고 여부에만 쓴다. 나머지 둘은 이 두 클래스를 쓰지 않는다.

## Consequences

- 던지는 타입이 바뀐다. 4xx·5xx 밖의 오류 응답을 `HttpClientError`·`HttpServerError`로 잡거나 `error.name`으로 거르던 코드는 `HttpStatusError`와 `statusCode`로 바꾼다.
- 4xx·5xx 밖의 상태를 보고할지는 ADR-0004대로 하위 클래스가 정한다. 보고 여부를 `instanceof HttpServerError`로 가르는 하위 클래스에서는 600 이상인 상태가 더 이상 보고되지 않는다(3xx는 전에도 보고되지 않았다).
- `HttpStatusError`를 직접 만든 객체가 라이브러리 기본 경로에서도 나온다. `HttpStatusError`를 추상처럼 다루던 코드는 없는지 확인한다.
- ADR-0001의 "5xx는 `ServerError`, 그 밖은 `ClientError`" 문장은 이 ADR이 대신한다. ADR-0001은 이미 ADR-0004로 대체된 상태라 `status`는 그대로 둔다.

## 재검토 조건

- 4xx·5xx 밖의 특정 범위를 호출처가 타입으로 가려야 하는 경우가 생길 때. 후보 3을 다시 본다.
