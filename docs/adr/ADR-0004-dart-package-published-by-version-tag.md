---
id: ADR-0004
status: Accepted
date: 2026-12-22
scope:
  - dart/
  - release-please-config.json
  - .release-please-manifest.json
  - .github/workflows/release-please-dart.yml
  - .github/workflows/publish-dart.yml
  - .github/workflows/dart-ci.yml
supersedes: []
---

# ADR-0004: Dart 패키지는 release-please의 릴리스 PR로 버전을 올리고 `dart-v<버전>` 태그로 pub.dev에 올린다

## Context

buppy 모바일의 generic CRUD 계층(domain, data, HTTP 포트, 요청 오류)은 Python·TypeScript 구현과 같은 와이어 규격을 따른다. Dart만 buppy 안에 두면 규격을 바꿀 때 세 구현이 한 PR에서 보이지 않는다. 그래서 이 레포에 Dart 패키지 `aioia_core`를 둔다(설계: buppy `docs/design/20261203-1738-mobile-crud-core-package-split.tdd.md`).

Python과 TypeScript는 main push 실행 하나에서 semantic-release가 커밋 메시지로 버전을 정하고, 버전 줄을 CI 작업 폴더에서만 고친 뒤 바로 게시한다. 레포의 버전 줄(`package.json`, `pyproject.toml`)은 `0.1.0`으로 남는다. Dart는 이 방식을 그대로 쓸 수 없다. 제약은 셋이다.

- pub.dev 자동 게시는 태그 push로 시작한 실행만 받는다([Dart 문서](https://dart.dev/tools/pub/automated-publishing)). main push 실행은 OIDC 토큰의 ref가 `refs/heads/main`이라 거부된다. 버전 결정(main push)과 게시(태그 push)가 서로 다른 실행이 된다.
- `GITHUB_TOKEN`으로 만든 태그는 다른 워크플로를 시작하지 않는다(GitHub 규칙). 태그를 자동으로 만들어 게시까지 이으려면 PAT나 GitHub App 토큰이 필요하다.
- `dart pub publish`는 버전을 `pubspec.yaml`에서만 읽고, pub.dev는 태그의 버전과 `pubspec.yaml`의 `version`이 같아야 한다. 공식 재사용 워크플로(`dart-lang/setup-dart/.github/workflows/publish.yml@v1`)는 태그 커밋을 그대로 체크아웃해 패키징하고 게시 전에 명령을 끼울 입력이 없으므로, 이 워크플로를 쓰려면 새 버전이 태그 커밋에 들어 있어야 한다. main은 승인 1개가 필요한 보호 브랜치라 그 커밋은 PR로만 들어간다.

공식 재사용 워크플로는 검증·패키징 작업을 `permissions: {}`로 돌리고, 패키징을 네트워크 없이(`unshare -n`) 하며, `id-token: write`는 레포를 체크아웃하지 않는 게시 작업에만 준다. 액션은 SHA로 고정돼 있고 dart-lang이 관리한다.

## 후보

1. **사람이 `pubspec.yaml`·`CHANGELOG.md` 버전을 올리는 PR을 머지한 뒤 `dart-v<버전>` 태그를 push하고, 공식 재사용 워크플로로 게시한다.**
   - 장점: 토큰이 필요 없다. 게시 워크플로는 dart-lang이 관리한다. 태그 커밋과 게시 내용이 같다.
   - 단점: 버전을 사람이 정한다. 태그를 잊으면 게시가 안 된다.
2. **release-please가 릴리스 PR을 열고, 머지되면 App 토큰으로 태그를 만들어 공식 재사용 워크플로를 시작한다.**
   - release-please의 `dart` 타입이 `pubspec.yaml`과 `CHANGELOG.md`를 고치고, component가 `dart`이면 태그가 `dart-v<버전>`이다.
   - 장점: 커밋 메시지로 버전이 정해진다. 버전이 레포에 커밋되므로 공식 재사용 워크플로를 그대로 쓴다. 릴리스 PR 승인이 게시 전 사람 관문이 된다.
   - 단점: GitHub App(Client ID와 private key)과 설정 파일 둘(`release-please-config.json`, `.release-please-manifest.json`), 워크플로 하나가 는다. 릴리스마다 릴리스 PR을 승인·머지해야 한다.
3. **main push에서 semantic-release가 App 토큰으로 태그만 만들고, 직접 짠 태그 워크플로가 태그의 버전을 `pubspec.yaml`에 써 넣어 게시한다(Python·TS처럼 버전은 CI 안에서만 고친다).**
   - 장점: 릴리스 PR이 없다. 레포 구조가 Python·TS와 가장 비슷하다.
   - 단점: App 토큰이 필요하다. 공식 재사용 워크플로에 끼울 자리가 없어 검증·패키징·게시 작업 분리, 네트워크 차단, SHA 고정을 직접 만들고 원본 변경을 따라가야 한다. 버전 결정과 게시가 다른 실행이라 CHANGELOG를 태그 실행에서 다시 만들어야 한다. semantic-release는 마지막 태그 뒤 모든 커밋을 보므로 `dart/` 커밋만 보려면 모노레포 플러그인이 필요하다. 태그 커밋과 게시 내용이 달라, 생성물까지 레포에 두어 게시 파일과 레포 파일을 대조하기 쉽게 하라는 Dart 문서의 권장과 반대 방향이다.
4. **pub.dev에 올리지 않고 git 의존으로 쓴다.**
   - 장점: 게시 설정이 없다.
   - 단점: 버전 제약(`^0.1.0`)을 못 쓰고 소비처가 태그나 커밋을 고정해야 한다.

## Decision

후보 2를 택한다. 다른 두 패키지처럼 버전과 변경 기록을 커밋 메시지에서 만들면서, 게시는 dart-lang이 관리하는 워크플로에 맡긴다. 비용은 GitHub App 하나와 릴리스마다의 승인 한 번이다. 후보 3은 같은 토큰이 필요하면서 게시 워크플로 관리까지 떠안으므로 택하지 않는다.

패키지는 `dart/`에 두고 이름은 `aioia_core`다.

- `dart-ci.yml`: 포맷·분석·테스트와 `dart pub publish --dry-run`을 PR마다 돌린다.
- `release-please-dart.yml`: main의 `dart/` 커밋으로 릴리스 PR을 열고, 머지되면 `dart-v<버전>` 태그를 만든다. 태그를 만드는 App의 권한은 Contents와 Pull requests 쓰기다. client ID는 레포 변수 `RELEASE_APP_CLIENT_ID`, private key는 시크릿 `RELEASE_APP_PRIVATE_KEY`에 둔다.
- `publish-dart.yml`: 태그 push에서 공식 재사용 워크플로로 게시한다. pub.dev의 태그 패턴은 `dart-v{{version}}`이다.

버전은 `dart/` 파일을 바꾼 squash 커밋(PR 제목)의 타입으로 정한다. 1.0.0 전에는 Dart 관례([Package versioning](https://dart.dev/tools/pub/versioning))를 따라 호환을 깨는 변경은 가운데 자리(0.1.x → 0.2.0)를, `feat`과 `fix`는 마지막 자리를 올린다.

첫 릴리스는 다음 순서다. pub.dev는 없는 패키지를 자동 게시로 만들 수 없기 때문이다.

1. release-please가 여는 0.1.0 릴리스 PR을 머지한다(manifest의 `0.0.0`과 `initial-version`이 첫 버전을 0.1.0으로 정한다).
2. `dart-v0.1.0` 태그가 생기고 게시 실행은 실패한다.
3. 사람이 그 태그를 체크아웃해 `dart pub publish`로 올리고, pub.dev에서 자동 게시를 켠다.

서버 공용 오류 코드 16개는 Python·TypeScript·Dart가 각자 정의한다. `dart/test/errors/error_codes_test.dart`가 세 목록이 같은지 비교하고, `dart-ci.yml`은 Python·TypeScript의 오류 코드 파일이 바뀌어도 돈다.

## Consequences

- Dart 패키지를 고치려면 aioia-core PR, 릴리스 PR 승인·머지, buppy의 의존 버전 올리기 PR이 필요하다.
- 같은 레포의 Python·TypeScript와 릴리스 방식이 다르다. 이 문서가 그 이유다.
- App의 private key를 가진 쪽은 태그를 만들어 게시를 시작할 수 있고, 태그를 push할 수 있는 사람도 같다. Dart 문서는 태그 보호 규칙이 유연하지 않다며 GitHub 배포 환경을 권한다. pub.dev에서 "Require GitHub Actions environment"를 켜고, GitHub에 required reviewers가 있는 `pub.dev` 환경을 만든 뒤 `publish-dart.yml`에 `environment: pub.dev`를 넘기는 것을 권한다. 환경 이름은 OIDC 토큰에 실리므로 워크플로 파일을 고쳐도 우회되지 않는다. 이 설정은 이 PR에 들어 있지 않다.
