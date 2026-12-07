---
id: ADR-0002
status: Accepted
date: 2026-12-07
scope:
  - python/aioia_core/fastapi/base_crud_router.py
supersedes: []
---

# ADR-0002: BaseCrudRouter가 받아들일 토큰의 대상과 종류를 소비처가 옵션으로 정한다

## Context

`BaseCrudRouter`의 `get_user_id_from_token`은 `jwt.decode(token, key, algorithms=["HS256"])`만 부른다. 기대하는 대상(`audience`)을 넘기지 않고, `token_type` 같은 토큰 종류도 보지 않는다.

그런데 python-jose는 `audience`를 받지 않았을 때 `aud` claim이 있는 토큰을 `Invalid audience`로 거부한다. 이 패키지가 의도해서 만든 방어가 아니라 라이브러리 기본값이다. 소비처가 `aud`가 있는 토큰을 이 라우터에서 받고 싶어도, 받는 쪽이 자기 대상을 알릴 방법이 없다.

소비처 buppy는 서명 키 하나(HS256)로 두 종류의 토큰을 만든다. 앱 로그인 토큰은 `aud`가 없다. 인가 서버 토큰은 `sub`, `iss`, `aud`, `iat`, `exp`, `jti`, `client_id`, `scopes`, `token_type`을 담고, `token_type`은 `access` 또는 `refresh`다. 두 토큰이 같은 REST 라우터에 오므로, 라우터가 (1) 자기 대상을 가리키는 토큰과 `aud`가 없는 토큰을 함께 받고, (2) 대상이 다른 토큰과 액세스 토큰이 아닌 토큰을 거부해야 한다.

설치된 python-jose로 실험한 결과다(3.5.0과 하한인 3.3.0에서 같다). 이 패키지는 `python-jose = "^3.3.0"`을 요구한다.

| `audience` 인자 | 토큰의 `aud` | 결과 |
|---|---|---|
| 없음 | 없음 | 통과 |
| 없음 | `X` 또는 `[X, Y]` | 거부 (`Invalid audience`) |
| `A` | 없음 | **통과** (`_validate_aud`가 `aud`가 없으면 바로 반환) |
| `A` | `A` 또는 `[B, A]` | 통과 |
| `A` | `B` 또는 `[B, C]` | 거부 (`Invalid audience`) |
| `A` | 문자열도 문자열 목록도 아님 | 거부 (`Invalid claim format in token`) |
| `["A"]` (목록) | 무엇이든 | 모든 토큰에서 `audience must be a string or None` 오류 |

`jwt_audience`와 `jwt_accepted_token_type`을 넘기지 않은 `BaseCrudRouter`(python-jose 3.5.0)에 인가 서버 토큰을 그대로 보낸 결과는 다음과 같다.

| 토큰 | 결과 |
|---|---|
| 액세스 토큰 (`aud`, `token_type=access`) | 401 (`Invalid audience`) |
| 리프레시 토큰 (`aud`, `token_type=refresh`) | 401 (`Invalid audience`) |
| `aud`가 없는 리프레시 토큰 | **200** |

액세스 토큰과 리프레시 토큰이 모두 거부되는 이유는 토큰 종류를 봐서가 아니라 `aud`가 있어서다.

## 후보

1. **옵션 둘을 독립적으로 둔다.** `jwt_audience`와 `jwt_accepted_token_type`, 둘 다 기본값 `None`.
   - 장점: 소비처가 필요한 검사만 켠다. 아무것도 안 넘기면 동작이 그대로다.
   - 단점: 파라미터가 둘 는다.
2. **`jwt_audience` 하나만 두고, 설정하면 토큰 종류도 함께 검사한다.**
   - 장점: 파라미터가 하나다.
   - 단점: 대상만 검사하고 싶은 소비처에도 `token_type` claim의 이름과 값이라는 한 발급자의 관례가 따라온다. 켜는 이유가 둘인데 스위치가 하나다.
3. **옵션 없이 항상 검사한다.**
   - 장점: 기본값이 안전하다.
   - 단점: `token_type`이 `refresh`이지만 `aud`가 없는 토큰이 지금은 통과한다. 이를 쓰던 소비처의 동작이 소비처가 모르는 사이에 바뀌므로 하위 호환을 깬다.
4. **소비처가 자기 의존성으로 감싼다.**
   - 장점: 라이브러리 변경이 없다.
   - 단점: `get_current_user_role`과 `get_admin_user`가 클로저 안의 `get_user_id_from_token`을 직접 `Depends`로 걸어서 바깥에서 갈아끼울 수 없다. 소비처마다 같은 디코딩을 반복한다.

## Decision

후보 1을 고른다. `BaseCrudRouter.__init__`의 `manager_factory` 뒤에 키워드 전용 파라미터 둘을 더한다.

```python
*,
jwt_audience: str | None = None,
jwt_accepted_token_type: str | None = None,
```

- `jwt_audience`: `jwt.decode`의 `audience`로 넘긴다. `aud`가 있으면 이 값이거나 이 값을 포함한 목록이어야 통과한다. `aud`가 없는 토큰은 통과한다.
- `jwt_accepted_token_type`: `token_type` claim이 있으면 이 값과 정확히 같아야 통과한다. 값이 `null`이거나 문자열이 아니어도 claim이 있는 것으로 보고 거부한다. claim이 없는 토큰은 통과한다.
- 둘 다 `None`(기본값)이면 `get_user_id_from_token`은 `audience` 없이 디코딩하고 `token_type`을 읽지 않는다. 이 동작을 고정하는 테스트가 `TestJwtValidationDefaults`다.
- 거부는 기존과 같은 `401`, `code=INVALID_TOKEN`, `WWW-Authenticate: Bearer`다.
- 빈 문자열이나 문자열이 아닌 값은 라우터를 만들 때 `ValueError`를 낸다. 빈 문자열은 비어 있는 설정이 검사를 조용히 끄고, 목록은 python-jose가 모든 요청을 거부하기 때문이다.
- 라우터의 속성으로 `jwt_audience`, `jwt_accepted_token_type`을 읽을 수 있다(`jwt_secret_key`와 같다).

## Rationale

- 하위 호환: 옵션을 넘기지 않으면 `audience=None`(python-jose의 기본 인자)으로 디코딩하고 `token_type`은 읽지 않는다. 소비처는 이 라이브러리를 올려도 코드를 바꾸지 않아도 되고 인증 결과도 그대로다(후보 3을 고르지 않은 이유).
- 대상이 없는 토큰을 통과시키는 이유: 발급자를 한 번에 바꿀 수 없다. `aud`가 없는 기존 토큰과 `aud`가 있는 새 토큰이 함께 도는 기간이 필요하다. 이 동작은 python-jose에 기댄 것이므로 테스트(`test_token_without_aud_is_accepted`)가 고정한다.
- 두 검사를 독립으로 둔 이유: 후보 2의 단점. 대상은 표준 claim이고 `token_type`은 발급자가 정한 claim이라, 둘의 채택 시점이 다를 수 있다.
- claim 이름 `token_type`은 라이브러리에 고정하고 값만 소비처가 정한다. "특정 프로젝트 규칙 하드코딩 지양"(`CLAUDE.md`)에 가장 적게 어긋나는 선이다. 이름까지 설정하게 하면 옵션이 셋이 되는데, 지금 필요한 소비처가 없다.

## Consequences

- 소비처는 라우터마다 옵션을 키워드로 넘긴다. `JWTSettings`에는 넣지 않는다. 라우터가 받아들일 대상은 라우터(표면)마다 다를 수 있기 때문이다.
- **`jwt_audience`만으로는 `aud`가 없는 토큰이 막히지 않는다.** 이 옵션이 막는 것은 다른 대상을 가리키는 토큰뿐이다. `aud`를 필수로 하려면 모든 발급자가 `aud`를 붙인 뒤에 따로 옵션을 더하고 새 ADR로 정한다.
- `jwt_accepted_token_type`은 `token_type` claim만 본다. 토큰 종류를 다른 이름의 claim에 담는 발급자의 토큰은 가려지지 않는다. 예를 들어 flask-jwt-extended 4.6.0은 액세스·리프레시 토큰을 모두 `aud` 없이 발급하고 종류를 `type` claim(`access`/`refresh`)에 담는다(실험으로 확인). 이 리프레시 토큰은 두 옵션을 모두 켜도 통과한다. 막으려면 발급자가 `token_type`을 추가 claim으로 넣거나(이미 발급된 토큰에는 claim이 없어 만료될 때까지 통과한다), claim 이름을 옵션으로 받는 새 결정이 필요하다.
- 이 패키지는 python-jose의 "`aud`가 없으면 통과" 동작에 의존한다. 이 동작이 바뀐 버전에서는 `TestJwtAudience`가 실패한다.
- `audience`는 하나만 받는다(python-jose가 문자열 하나만 받는다). 토큰의 `aud`가 목록이면 그중 하나가 일치하면 된다.
- `iss`는 이 결정에서 검증하지 않는다. 같은 방식의 옵션(`jwt_issuer`)이 필요하면 새 ADR로 더한다.
- 소비처가 `aud`가 있는 토큰을 이 라우터로 받으려면, 그 토큰의 `aud`와 같은 값을 `jwt_audience`에 넘겨야 한다.

## 재검토 조건

- 모든 발급자가 `aud`를 붙이게 돼서 `aud` 없는 토큰을 거부해야 할 때.
- 소비처가 `token_type`이 아닌 이름의 claim(예: flask-jwt-extended의 `type`)으로 토큰 종류를 구분해야 하거나 두 값 이상을 받아야 할 때.
- 하나의 라우터가 대상을 둘 이상 받아야 할 때.
- `iss` 검증이 필요할 때.
- python-jose를 다른 JWT 라이브러리로 바꿀 때. `aud` 처리 동작을 위 실험표로 다시 확인한다.
