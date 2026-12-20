---
id: ADR-0004
status: Accepted
date: 2026-12-20
scope:
  - dart/
  - .github/workflows/publish-dart.yml
  - .github/workflows/dart-ci.yml
supersedes: []
---

# ADR-0004: Dart 패키지는 `dart-v<버전>` 태그를 사람이 만들어 pub.dev에 올린다

## Context

buppy 모바일의 generic CRUD 계층(domain, data, HTTP 포트, 요청 오류)은 Python·TypeScript 구현과 같은 와이어 규격을 따른다. Dart만 buppy 안에 두면 규격을 바꿀 때 세 구현이 한 PR에서 보이지 않는다. 그래서 이 레포에 Dart 패키지 `aioia_core`를 둔다(설계: buppy `docs/design/20261203-1738-mobile-crud-core-package-split.tdd.md`).

Python과 TypeScript는 main에 push하면 semantic-release가 커밋 메시지로 버전을 정하고 태그를 만들어 올린다. Dart에는 그 길을 쓸 수 없다. pub.dev는 GitHub Actions 자동 게시를 태그 push로 시작한 워크플로에서만 받고, 태그 없이 시작한 게시는 거부한다([Dart 문서](https://dart.dev/tools/pub/automated-publishing)). main push로 시작하는 워크플로는 pub.dev의 trusted publishing 대상이 될 수 없다.

## 후보

1. **사람이 `pubspec.yaml`의 `version`을 올리는 PR을 머지한 뒤 `dart-v<버전>` 태그를 push한다.**
   - 장점: pub.dev 규칙과 맞고, 설정할 것이 워크플로 하나다. 버전은 `pubspec.yaml`, `CHANGELOG.md`, 태그 셋이 같다.
   - 단점: 태그를 잊으면 게시가 안 된다. 커밋 메시지로 버전이 자동으로 정해지지 않는다.
2. **main push에서 semantic-release가 태그를 만들고, 그 태그가 게시 워크플로를 시작한다.**
   - 단점: `GITHUB_TOKEN`으로 만든 태그 push는 다른 워크플로를 시작하지 않는다(GitHub 규칙). 별도 토큰(PAT 또는 앱)과 `pubspec.yaml` 버전을 고치는 플러그인이 더 필요하다. 이 패키지에 쓸 만큼의 이득이 없다.
3. **pub.dev에 올리지 않고 git 의존으로 쓴다.**
   - 장점: 게시 설정이 없다.
   - 단점: 버전 제약(`^0.1.0`)을 못 쓰고 소비처가 태그나 커밋을 고정해야 한다.

## Decision

후보 1을 택한다. 패키지는 `dart/`에 두고 이름은 `aioia_core`다. `dart-ci.yml`이 포맷·분석·테스트와 `dart pub publish --dry-run`을 PR마다 돌리고, `publish-dart.yml`이 `dart-v<버전>` 태그 push에서 `dart-lang/setup-dart`의 재사용 워크플로로 게시한다. pub.dev의 태그 패턴은 `dart-v{{version}}`이다.

게시 순서: ① 버전을 올리는 PR 머지(`pubspec.yaml`, `CHANGELOG.md`) ② 머지된 커밋에 `dart-v<버전>` 태그 push. 처음 한 번은 pub.dev에 패키지가 있어야 관리 화면이 열리므로 사람이 `dart pub publish`로 0.1.0을 올리고, 그 뒤 자동 게시를 켠다.

서버 공용 오류 코드 16개는 Python·TypeScript·Dart가 각자 정의한다. `dart/test/errors/error_codes_test.dart`가 세 목록이 같은지 비교하고, `dart-ci.yml`은 Python·TypeScript의 오류 코드 파일이 바뀌어도 돈다.

## Consequences

- Dart 패키지를 고치려면 aioia-core PR 하나, 버전 올리기 PR 하나, 태그 push, buppy의 의존 버전 올리기 PR 하나가 필요하다.
- 같은 레포의 Python·TypeScript와 릴리스 방식이 다르다. 이 문서가 그 이유다.
- 태그를 만들 수 있는 사람이 게시를 시작할 수 있다. 태그 보호 규칙(`dart-v*`)을 GitHub에 걸어 두는 것을 권한다. 규칙 설정은 이 PR에 들어 있지 않다.
