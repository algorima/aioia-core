# aioia_core (Dart)

AIoIA REST 규격(목록 쿼리, `{data: ...}` 봉투, 구조화된 오류)을 따르는 서버용 generic CRUD 계층입니다. Flutter와 HTTP 라이브러리에 의존하지 않고, HTTP는 `CrudHttpClient` 포트로 주입합니다.

```dart
final source = CrudApiRemoteDataSource<StudioDto>(
  httpClient: myHttpClient, // CrudHttpClient 구현
  resourcePath: '/api/v2/studios',
  fromJson: StudioDto.fromJson,
);
```

요청 실패는 `ApiRequestException`(`ApiException`, `NetworkException`, `InvalidResponseException`)으로 던집니다. 서버 공용 오류 코드 16개는 `ErrorCodes`에 있습니다.

## 개발

```bash
cd dart
dart pub get
dart format --output=none --set-exit-if-changed .
dart analyze --fatal-infos
dart test
```

## 배포

`dart-v<버전>` 태그를 push하면 `publish-dart.yml`이 pub.dev에 올립니다(trusted publishing). 버전은 `pubspec.yaml`, `CHANGELOG.md`, 태그가 같아야 합니다. 근거: `docs/adr/ADR-0004-dart-package-published-by-version-tag.md`.
