---
id: ADR-0005
status: Accepted
date: 2026-12-22
scope:
  - typescript/src/errors/exceptions.ts
supersedes: []
---

# ADR-0005: 상태 코드 오류 클래스는 `HttpStatusError`로 부른다

## Context

ADR-0004는 오류 클래스 이름을 정하면서 "HTTP 오류 상태의 응답이 왔다"는 클래스를 `HttpError`로 불렀다(ky·got의 `HTTPError`와 같은 뜻). 이 ADR은 그 표의 이 한 줄만 바꾼다. ADR-0004의 나머지(계층, 보고 규칙, 다른 이름)는 그대로다.

당시 후보는 `HttpError`와 `HttpStatusError` 둘이었다. 이름만 주고 뜻과 상속 구조를 맞히게 한 시험(안마다 맥락 없는 에이전트 3명)에서 두 안의 읽힘이 같았고, 선례(got·ky)와 길이로 `HttpError`를 골랐다. Dart 패키지로의 이식은 따지지 않았다.

이 ADR을 쓸 때 Dart 패키지는 아직 머지되지 않았다(#60). #60의 오류 클래스는 3.x 이름을 옮긴 것(`ApiRequestException`, `ApiException` 등)이고, #60 코멘트(2026-12-22 10:32Z)는 "Dart 오류 이름을 TypeScript(ADR-0004)와 똑같이 맞출 때 겹치는 이름"으로 `HttpError`를 `HttpException`으로 옮긴 표를 냈다. 같은 코멘트에서 다른 이름도 `Error`를 `Exception`으로 바꿨다(`ResponseContractError`만 그대로). 이렇게 옮긴 `HttpException`은 `dart:io`의 같은 이름 클래스(전송 실패)와 겹친다. #60은 HTTP 전송을 `CrudHttpClient` 포트로 받으므로, 그 포트를 `dart:io`의 `HttpClient`로 구현하는 사람은 두 `HttpException`을 한 파일에서 다루게 된다.

#60 코멘트는 11:25Z에 이름을 바꾸자고 했다가 12:01Z에 겹침을 그대로 두어도 된다고 보았다. `package:http`와 dio가 `dart:io`의 `HttpException`을 감싸 앱 코드까지 올라오지 않고, `dart:io`의 `HttpClient`를 직접 쓰는 경우는 README에 `import 'dart:io' hide HttpException;`을 적으면 된다는 근거였다. 아래 확인에서 `hide`나 prefix를 빠뜨려도 진단이 없다는 것이 드러나, README 안내만으로는 실수를 막지 못한다고 보고 뒤집었다.

Dart 3.10.9로 확인한 동작:

- `dart:io`와 일반 라이브러리가 같은 이름을 내보내면 오류 없이 일반 라이브러리 쪽이 이긴다. 그래서 `on HttpException`은 조용히 패키지 쪽을 가리키고 `dart:io`의 전송 실패는 잡히지 않고 빠져나간다(`dart run`으로 확인).
- `hide`·`as` prefix를 써도 prefix를 한 번 빠뜨리면 같은 일이 일어나고 진단이 없다.
- `dart analyze`는 설정 없음, `package:lints` recommended, `flutter_lints`, 전체 lint 규칙 234개 어느 것으로도 이를 짚지 않았다.

또 `HttpError`는 라이브러리마다 뜻이 갈린다. ky·got에서는 상태 코드 오류지만 httpx에서는 뿌리(`RequestError`와 `HTTPStatusError`의 부모)다. ADR-0004는 httpx와 got에서 `RequestError`의 뜻이 갈려 "겹치지 않는 이름을 골랐다"고 적었는데, `HttpError`도 같은 식으로 갈린다. httpx에서 같은 뜻의 클래스는 `HTTPStatusError`다.

## 후보

1. **`HttpError`를 두고 Dart만 다른 이름(`HttpStatusException`)을 쓴다**
   - 장점: TypeScript는 바뀌지 않는다.
   - 단점: 두 언어의 이름 대응에 예외가 생겨 대응표를 따로 관리해야 한다. httpx와 뜻이 갈리는 문제는 남는다.
2. **`HttpStatusError`를 정식 이름으로 더하고 `HttpError`를 폐기 예정 별칭으로 남긴다**
   - 장점: 4.x minor로 나가고 아무것도 깨지지 않는다.
   - 단점: 같은 클래스에 이름이 둘인 기간이 생기고, 다음 메이저에서 한 번 더 지워야 한다.
3. **`HttpError`를 `HttpStatusError`로 바꾸고 메이저를 올린다**
   - 장점: 이름이 하나로 끝나고, 같은 방식으로 옮기면 Dart는 `HttpStatusException`이 되어 대응표에 예외가 없다.
   - 단점: 메이저 변경. 4.0.0 직후의 메이저다.

## Decision

- 상태 코드 오류 클래스의 이름은 `HttpStatusError`다. `HttpError`는 내보내지 않는다(별칭 없음).
- `error.name`도 `"HttpStatusError"`다.
- Dart 패키지의 이름은 이 ADR이 정하지 않는다. #60 10:32Z 코멘트의 표처럼 `Error`를 `Exception`으로 옮기면 같은 클래스는 `HttpStatusException`이 되어 `dart:io`와 겹치지 않는다.

## Rationale

- 후보 3을 골랐다. 확인한 소비처는 buppy(타입 import 4곳)와 trade-safety(오류 클래스를 쓰지 않음)뿐이라, 별칭 기간을 두는 비용(후보 2)이 얻는 것보다 크다.
- 당시 `HttpError`를 고른 근거는 시험이 비긴 상태에서의 선례와 길이였다. Dart 이름을 #60 10:32Z 코멘트의 표처럼 옮길 때의 `dart:io` 충돌과 httpx와의 뜻 차이는 그 근거보다 무겁다.

## Consequences

- 메이저 변경이다. `HttpError`를 import하거나 `error.name === "HttpError"`로 거르던 코드는 `HttpStatusError`로 바꾼다.
- peer 범위를 `<5.0.0`으로 막아 둔 소비 패키지(trade-safety)는 범위를 넓혀야 5.x와 함께 설치된다.
- `HttpClientError`·`HttpServerError`·`RequestFailedError`·`NetworkError`·`ResponseContractError`는 바뀌지 않는다.

## 재검토 조건

- Dart 외의 언어로 이식할 때 `HttpStatus…` 이름이 그 언어의 표준 라이브러리와 겹치면 다시 본다.
