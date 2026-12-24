# aioia_core (Dart)

AIoIA REST 규격(목록 쿼리, `{data: ...}` 봉투, 구조화된 오류)을 따르는 서버용 generic CRUD 계층입니다. Flutter와 HTTP 라이브러리에 의존하지 않고, HTTP는 `CrudHttpClient` 포트로 주입합니다.

```dart
final source = CrudApiRemoteDataSource<StudioDto>(
  httpClient: myHttpClient, // CrudHttpClient 구현
  resourcePath: '/api/v2/studios',
  fromJson: StudioDto.fromJson,
);
```

요청 실패는 `RequestFailedException`(`HttpStatusException`, `NetworkException`)으로 던지고, 4xx·5xx는 `isClientError`·`isServerError`로 가릅니다. 어떤 요청 실패를 보고할지는 앱이 정합니다. 응답이 계약을 어기면 결함이므로 보고한 뒤 `ResponseContractError`(`Error`)로 던집니다. 서버 공용 오류 코드 16개는 `ErrorCodes`에 있습니다.

## 개발

```bash
cd dart
dart pub get
dart format --output=none --set-exit-if-changed .
dart analyze --fatal-infos
dart test
```

## 배포

main에 `dart/`를 바꾼 `feat`·`fix` 커밋이 들어가면 release-please가 릴리스 PR을 열고 `pubspec.yaml`과 `CHANGELOG.md`를 고칩니다. 그 PR을 머지하면 `dart-v<버전>` 태그가 생기고 `publish-dart.yml`이 pub.dev에 올립니다(trusted publishing). 버전과 태그는 손으로 고치지 않습니다. 근거: `docs/adr/ADR-0008-dart-package-published-by-version-tag.md`.
