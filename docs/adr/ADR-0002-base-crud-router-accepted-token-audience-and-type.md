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

`BaseCrudRouter`의 `get_user_id_from_token`은 `jwt.decode(token, key, algorithms=["HS256"])`만 부른다. 기대하는 대상(`audience`)을 넘기지 않고, 토큰 종류(액세스인지 리프레시인지)를 담은 claim도 보지 않는다.

그런데 python-jose는 `audience`를 받지 않았을 때 `aud` claim이 있는 토큰을 `Invalid audience`로 거부한다. 이 패키지가 의도해서 만든 방어가 아니라 라이브러리 기본값이다. 소비처가 `aud`가 있는 토큰을 이 라우터에서 받고 싶어도, 받는 쪽이 자기 대상을 알릴 방법이 없다.

소비처 buppy는 서명 키 하나(HS256)로 두 발급자의 토큰을 받는다. 두 발급자는 토큰 종류를 담는 claim의 이름이 다르다.

| 발급자 | `aud` | 종류 claim | 담는 claim |
|---|---|---|---|
| 앱 로그인 (flask-jwt-extended 4.6.0) | 없음 | `type` (`access`/`refresh`) | `csrf`, `exp`, `fresh`, `iat`, `jti`, `nbf`, `sub`, `type` (라이브러리가 기본으로 쓰는 claim. buppy는 액세스 토큰에 `additional_claims`로 `roles`를 더하지만 이 검사는 읽지 않는다) |
| 인가 서버 | 있음 | `token_type` (`access`/`refresh`) | `sub`, `iss`, `aud`, `iat`, `exp`, `jti`, `client_id`, `scopes`, `token_type` |

flask-jwt-extended 4.6.0은 종류를 항상 `type`에 쓰고 이 이름을 바꾸는 설정 키가 없다(`tokens.py`의 `_encode_jwt`, `config.py`에서 확인). 두 토큰이 같은 REST 라우터에 오므로, 라우터가 (1) 자기 대상을 가리키는 토큰과 `aud`가 없는 토큰을 함께 받고, (2) 대상이 다른 토큰과 액세스 토큰이 아닌 토큰을 거부해야 한다. (2)를 위해 한쪽 이름의 claim만 요구하면 다른 발급자의 토큰이 모두 막히고, 한쪽 이름만 읽으면 다른 발급자의 리프레시 토큰이 통과한다.

설치된 python-jose로 실험한 결과다(3.5.0과 하한인 3.3.0에서 같다). 이 패키지는 `python-jose = "^3.3.0"`을 요구한다.

| `audience` 인자 | 토큰의 `aud` | 결과 |
|---|---|---|
| 없음 | 없음 | 통과 |
| 없음 | 문자열이나 문자열 목록 (`X`, `[X, Y]`, `""`, `[]`, `["", X]` 모두) | 거부 (`Invalid audience`) |
| `A` | 없음 | **통과** (`_validate_aud`가 `aud`가 없으면 바로 반환) |
| `A` | `A` 또는 `[B, A]` | 통과 |
| `A` | `B` 또는 `[B, C]` | 거부 (`Invalid audience`) |
| `A` | 문자열도 문자열 목록도 아님 | 거부 (`Invalid claim format in token`) |
| `["A"]` (목록) | 무엇이든 | 모든 토큰에서 `audience must be a string or None` 오류 |
| `""` (빈 문자열) | 없음 | 통과 |
| `""` | `""` 또는 `""`를 포함한 문자열 목록 (`["", X]`, `[X, ""]`) | **통과** (빈 문자열도 기대 대상으로 그대로 비교한다) |
| `""` | `""`가 없는 문자열이나 문자열 목록 (`X`, `[X, Y]`, `[]`) | 거부 (`Invalid audience`) |

`aud`가 문자열도 문자열 목록도 아니면(`null`, 숫자, 문자열이 아닌 값이 섞인 목록) `audience` 인자가 없든 `""`이든 `A`이든 `Invalid claim format in token`으로 거부된다. `audience`를 `""`로 넘길 때와 넘기지 않을 때가 다른 토큰은 `aud`가 `""`이거나 `""`를 포함한 문자열 목록인 토큰뿐이다(앞의 경우 통과, 뒤의 경우 거부).

`jwt_audience`와 `jwt_accepted_token_type`을 넘기지 않은 `BaseCrudRouter`(python-jose 3.5.0)에 두 발급자의 토큰을 그대로 보낸 결과는 다음과 같다. 로그인 토큰 행은 flask-jwt-extended 4.6.0으로 만든 실제 토큰이고, 인가 서버 토큰 행은 위 claim 구성을 python-jose로 서명해 만든 토큰이다.

| 토큰 | 결과 |
|---|---|
| 인가 서버 액세스 토큰 (`aud`, `token_type=access`) | 401 (`Invalid audience`) |
| 인가 서버 리프레시 토큰 (`aud`, `token_type=refresh`) | 401 (`Invalid audience`) |
| `aud`가 없는 인가 서버 리프레시 토큰 | **200** |
| 로그인 액세스 토큰 (`type=access`) | 200 |
| 로그인 리프레시 토큰 (`type=refresh`) | **200** |

인가 서버 토큰이 거부되는 이유는 토큰 종류를 봐서가 아니라 `aud`가 있어서다. `aud`가 없는 리프레시 토큰은 어느 발급자의 것이든 통과한다.

## 후보

1. **옵션 둘을 독립적으로 둔다.** `jwt_audience`와 `jwt_accepted_token_type`, 둘 다 기본값 `None`.
   - 장점: 소비처가 필요한 검사만 켠다. 아무것도 안 넘기면 동작이 그대로다.
   - 단점: 파라미터가 둘 는다.
2. **`jwt_audience` 하나만 두고, 설정하면 토큰 종류도 함께 검사한다.**
   - 장점: 파라미터가 하나다.
   - 단점: 대상만 검사하고 싶은 소비처에도 종류 claim의 이름과 값이라는 발급자의 관례가 따라온다. 켜는 이유가 둘인데 스위치가 하나다.
3. **옵션 없이 항상 검사한다.**
   - 장점: 기본값이 안전하다.
   - 단점: 종류 claim(`type`, `token_type`)이 `refresh`이지만 `aud`가 없는 토큰이 지금은 통과한다. 이를 쓰던 소비처의 동작이 소비처가 모르는 사이에 바뀌므로 하위 호환을 깬다.
4. **소비처가 자기 의존성으로 감싼다.**
   - 장점: 라이브러리 변경이 없다.
   - 단점: `get_current_user_role`과 `get_admin_user`가 클로저 안의 `get_user_id_from_token`을 직접 `Depends`로 걸어서 바깥에서 갈아끼울 수 없다. 소비처마다 같은 디코딩을 반복한다.
5. **종류 claim의 이름을 세 번째 옵션으로 받는다.** 예: `jwt_token_type_claim`.
   - 장점: 어떤 이름의 claim이든 받는다. 라이브러리에 발급자의 관례가 남지 않는다.
   - 단점: 옵션이 셋이 된다. 발급자가 둘이면 이름도 둘을 받아야 해서(목록) 옵션 하나로 끝나지 않는다. 지금 필요한 이름은 `type`과 `token_type` 둘뿐이다.

## Decision

후보 1을 고르고, 옵션을 둘로 유지한다(후보 5는 고르지 않는다). `BaseCrudRouter.__init__`의 `manager_factory` 뒤에 키워드 전용 파라미터 둘을 더한다.

```python
*,
jwt_audience: str | None = None,
jwt_accepted_token_type: str | None = None,
```

- `jwt_audience`: `jwt.decode`의 `audience`로 넘긴다. `aud`가 있으면 이 값이거나 이 값을 포함한 목록이어야 통과한다. `aud`가 없는 토큰은 통과한다.
- `jwt_accepted_token_type`: 토큰의 종류를 담는 두 claim, `type`과 `token_type`을 모두 본다(`base_crud_router.py`의 상수 `TOKEN_TYPE_CLAIMS` 하나가 이름을 정한다). 둘 중 있는 claim은 전부 이 값과 정확히 같아야 통과한다. 값이 `null`이거나 문자열이 아니어도 claim이 있는 것으로 보고 거부한다. 두 claim이 모두 있으면 둘 다 같아야 하고, 둘 다 없는 토큰은 통과한다. 그 밖의 이름의 claim은 읽지 않는다.
- 둘 다 `None`(기본값)이면 `get_user_id_from_token`은 `audience` 없이 디코딩하고 `type`도 `token_type`도 읽지 않는다. 이 동작을 고정하는 테스트가 `TestJwtValidationDefaults`와 `TestJwtLoginTokensWithoutTokenTypeOption`이다.
- 거부는 기존과 같은 `401`, `code=INVALID_TOKEN`, `WWW-Authenticate: Bearer`다.
- 빈 문자열이나 문자열이 아닌 값은 라우터를 만들 때 `ValueError`를 낸다. 이 값들은 검사를 끄지 않고 의도하지 않은 규칙을 만든다. 아래 세 항목은 그 값을 받아들였다면 일어날 일이라서 라우터를 통해서는 요청까지 가지 않는다. 생성자를 거치지 않고 라우터의 `jwt_audience`·`jwt_accepted_token_type` 속성에 값을 넣어 요청을 보내 측정했다(python-jose 3.5.0). 빈 대상에 대한 python-jose 동작은 3.3.0에서도 같다.
  - 빈 `jwt_audience`: python-jose가 빈 문자열을 다른 값과 똑같이 기대 대상으로 비교한다(위 표). `aud`가 없는 토큰, `aud`가 `""`인 토큰, `""`를 포함한 문자열 목록인 토큰이 통과한다. `aud`가 있는 나머지 토큰은 모두 401이다(`[]`과 `null`·숫자 같은 형식 오류 포함). `audience`를 넘기지 않을 때와 다른 점은 `aud`가 `""`이거나 `""`를 포함한 문자열 목록인 토큰이 401이 아니라 통과한다는 것뿐이다.
  - 빈 `jwt_accepted_token_type`: 값이 `""`가 아닌 종류 claim이 하나라도 있는 토큰이 401이다(`null` 포함, 한쪽이 `""`여도 다른 쪽이 `""`가 아니면 401). 종류 claim이 없는 토큰은 통과하고, 있는 종류 claim이 모두 `""`인 토큰도 통과한다.
  - 목록: `jwt_audience`는 python-jose가 모든 요청에서 `audience must be a string or None` 오류를 내 401이 된다(`aud`가 없는 토큰도 마찬가지). `jwt_accepted_token_type`은 종류 claim과 `!=`로 비교하므로, 종류 claim이 있고 그 값이 같은 목록이 아닌 토큰이 401이다. 종류 claim이 없는 토큰은 통과한다.
  - 설정이 비어 있을 때 나오는 값이 의도한 설정일 수는 없으므로 시작할 때 알린다.
- 라우터의 속성으로 `jwt_audience`, `jwt_accepted_token_type`을 읽을 수 있다(`jwt_secret_key`와 같다).

두 옵션을 모두 켠 라우터(`jwt_audience="https://api.example.test"`, `jwt_accepted_token_type="access"`)에 토큰을 보낸 결과다. 로그인 토큰 행은 flask-jwt-extended 4.6.0이 만든 실제 토큰으로 확인했고, 테스트의 `make_login_claims`는 그 토큰과 같은 키 여덟 개를 담는다. 인가 서버 토큰 행은 위 Context 표의 claim 구성을 python-jose로 서명해 만든 토큰으로 확인했다(`TestJwtAuthServerShapedTokens`).

| 토큰 | 결과 |
|---|---|
| 로그인 액세스 토큰 (`type=access`, `aud` 없음) | 200 |
| 로그인 리프레시 토큰 (`type=refresh`, `aud` 없음) | **401** |
| 인가 서버 액세스 토큰 (`aud`가 이 대상, `token_type=access`) | 200 |
| 인가 서버 리프레시 토큰 (`aud`가 이 대상, `token_type=refresh`) | 401 |
| 인가 서버 액세스 토큰 (`aud`가 다른 대상) | 401 |

## Rationale

- 하위 호환: 옵션을 넘기지 않으면 `audience=None`(python-jose의 기본 인자)으로 디코딩하고 `type`도 `token_type`도 읽지 않는다. 소비처는 이 라이브러리를 올려도 코드를 바꾸지 않아도 되고 인증 결과도 그대로다(후보 3을 고르지 않은 이유).
- 대상이 없는 토큰을 통과시키는 이유: 발급자를 한 번에 바꿀 수 없다. `aud`가 없는 기존 토큰과 `aud`가 있는 새 토큰이 함께 도는 기간이 필요하다. 이 동작은 python-jose에 기댄 것이므로 테스트(`test_token_without_aud_is_accepted`)가 고정한다.
- 두 검사를 독립으로 둔 이유: 후보 2의 단점. 대상은 표준 claim이고 종류 claim은 발급자가 정한 claim이라, 둘의 채택 시점이 다를 수 있다.
- 종류 claim의 이름 `type`과 `token_type`은 라이브러리에 고정하고 값만 소비처가 정한다. "특정 프로젝트 규칙 하드코딩 지양"(`CLAUDE.md`)에 가장 적게 어긋나는 선이다. 다만 `type`은 flask-jwt-extended가 정한 이름이지만 `token_type`은 소비처의 인가 서버 코드가 정한 이름이라 한 프로젝트의 관례다. 이 원칙에 어긋나는 부분이고, 이름을 `TOKEN_TYPE_CLAIMS` 상수 하나에 모아 두는 것으로 그 범위를 좁힌다. 이름을 설정하게 하면 옵션이 셋이 되고, 발급자가 둘이면 이름도 둘이어야 해서 옵션 하나로 끝나지 않는다(후보 5).
- 두 claim을 모두 보는 이유: 한쪽 이름만 보면 다른 발급자의 리프레시 토큰이 통과한다(Context 표). 한쪽 이름을 필수로 요구하면 그 이름을 쓰지 않는 발급자의 토큰이 모두 막힌다. 그래서 "있는 claim은 모두 같아야 하고, 없는 claim은 요구하지 않는다"로 정한다.
- 둘 다 같아야 하는 이유: 한 토큰에 두 claim이 다른 값으로 들어 있으면 어느 쪽이 맞는지 라우터가 알 수 없다. 액세스가 아니라는 신호가 하나라도 있는 쪽으로 거부한다.

## Consequences

- 소비처는 라우터마다 옵션을 키워드로 넘긴다. `JWTSettings`에는 넣지 않는다. 라우터가 받아들일 대상은 라우터(표면)마다 다를 수 있기 때문이다.
- **`jwt_audience`만으로는 `aud`가 없는 토큰이 막히지 않는다.** 이 옵션이 막는 것은 다른 대상을 가리키는 토큰뿐이다. `aud`를 필수로 하려면 모든 발급자가 `aud`를 붙인 뒤에 따로 옵션을 더하고 새 ADR로 정한다.
- `jwt_accepted_token_type`은 `type`과 `token_type`만 본다. 종류를 이 둘이 아닌 이름의 claim에 담는 발급자의 토큰은 가려지지 않는다. 종류 claim이 하나도 없는 토큰도 통과한다. 이 옵션이 구분하는 것은 종류를 claim에 담아 발급한 토큰뿐이다.
- 옵션을 켜면 `type` 또는 `token_type`이라는 이름의 claim을 토큰 종류가 아닌 다른 뜻으로 쓰는 토큰도 값이 다르면 401이다. 그런 토큰을 받는 소비처는 이 옵션을 켜지 않는다(기본값은 두 claim을 읽지 않는다). 이름을 바꿔 받아야 하면 새 결정이 필요하다(후보 5).
- 이 패키지는 python-jose의 "`aud`가 없으면 통과" 동작에 의존한다. 이 동작이 바뀐 버전에서는 `TestJwtAudience`가 실패한다.
- `audience`는 하나만 받는다(python-jose가 문자열 하나만 받는다). 토큰의 `aud`가 목록이면 그중 하나가 일치하면 된다.
- `iss`는 이 결정에서 검증하지 않는다. 같은 방식의 옵션(`jwt_issuer`)이 필요하면 새 ADR로 더한다.
- 소비처가 `aud`가 있는 토큰을 이 라우터로 받으려면, 그 토큰의 `aud`와 같은 값을 `jwt_audience`에 넘겨야 한다.

## 재검토 조건

- 모든 발급자가 `aud`를 붙이게 돼서 `aud` 없는 토큰을 거부해야 할 때.
- 소비처가 `type`·`token_type`이 아닌 이름의 claim으로 토큰 종류를 구분해야 하거나, 이 두 이름을 종류가 아닌 뜻으로 쓰는 토큰을 받아야 하거나, 두 값 이상을 받아야 할 때.
- 하나의 라우터가 대상을 둘 이상 받아야 할 때.
- `iss` 검증이 필요할 때.
- python-jose를 다른 JWT 라이브러리로 바꿀 때. `aud` 처리 동작을 위 실험표로 다시 확인한다.
