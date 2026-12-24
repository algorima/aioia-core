/// Generic CRUD 데이터 소스가 쓰는 HTTP 포트.
///
/// 결과는 응답 본문을 디코드한 값이고 봉투(`{data: ...}`)를 벗기지 않습니다.
/// 구현체는 아래 실패 계약을 지킵니다.
///
/// - 응답이 오지 않으면 `NetworkException`을 던진다.
/// - 2xx가 아니면 `HttpStatusException`을 던진다
///   (`HttpStatusException.fromResponse`).
/// - 응답 객체는 있는데 상태 코드가 없으면(예: 인터셉터가 상태 코드 없이
///   응답을 만든 경우) 서버 응답이 아니라 결함이므로, 구현체의 보고 수단으로
///   보고하고 `ResponseContractError`를 던진다.
/// - 호출처가 취소한 요청은 실패가 아니므로 감싸지 않고 HTTP 클라이언트의
///   취소 예외를 그대로 던진다.
///
/// 인증 헤더, 401 갱신과 재시도, 익명 ID는 구현체가 쓰는 HTTP 클라이언트가
/// 맡고, 이 포트는 알지 못합니다.
abstract interface class CrudHttpClient {
  /// `GET [path]`. [query]는 쿼리 파라미터입니다.
  Future<Object?> get(String path, {Map<String, dynamic>? query});

  /// `POST [path]`.
  Future<Object?> post(String path, Map<String, dynamic> body);

  /// `PATCH [path]`.
  Future<Object?> patch(String path, Map<String, dynamic> body);

  /// `DELETE [path]`.
  Future<Object?> delete(String path);
}
