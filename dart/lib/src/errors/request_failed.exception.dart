/// 요청 실패의 뿌리.
///
/// aioia-core ADR-0004·ADR-0007대로 요청 실패는 [HttpStatusException]과
/// [NetworkException] 둘뿐입니다. 호출처는 "이 타입이면 요청 실패로
/// 처리하고, 아니면 버그로 다시 던진다"로 가릅니다. 이 가운데 어떤 실패를
/// 보고할지는 앱이 정합니다(ADR-0004). 응답이 계약을 어긴 결함은 이 계층
/// 밖의 `ResponseContractError`입니다.
sealed class RequestFailedException implements Exception {
  /// [RequestFailedException]을 생성합니다.
  const RequestFailedException();
}

/// 서버가 2xx가 아닌 상태 코드로 응답한 실패.
///
/// 4xx와 5xx는 하위 타입이 아니라 [isClientError]·[isServerError]로 가릅니다
/// (ADR-0007). 둘 다 `false`인 상태(1xx, 3xx, 600 이상)는 4xx와 달리
/// 요청이 잘못된 것이 아닙니다.
class HttpStatusException extends RequestFailedException {
  /// [HttpStatusException]을 생성합니다.
  const HttpStatusException({
    required this.statusCode,
    this.code,
    this.message,
  });

  /// 오류 응답 본문에서 [HttpStatusException]을 만듭니다.
  ///
  /// 백엔드는 `{"detail": {"detail": <메시지>, "code": <코드>}}` 중첩 형태와
  /// `{"detail": <메시지>, "code": <코드>}` 최상위 형태(예: 크레딧 충전 409)로
  /// 오류를 내려 줍니다. 본문의 `detail`은 [message]로 읽고, 해석할 수 없는
  /// 부분은 null로 둡니다.
  factory HttpStatusException.fromResponse(int statusCode, Object? body) {
    String? code;
    String? message;
    if (body is Map<String, dynamic>) {
      final nested = body['detail'];
      final error = nested is Map<String, dynamic> ? nested : body;
      final rawCode = error['code'];
      final rawDetail = error['detail'];
      code = rawCode is String ? rawCode : null;
      message = rawDetail is String ? rawDetail : null;
    }
    return HttpStatusException(
      statusCode: statusCode,
      code: code,
      message: message,
    );
  }

  /// 응답의 HTTP 상태 코드.
  final int statusCode;

  /// 서버가 내려준 오류 코드 (예: `RESOURCE_NOT_FOUND`). 없으면 null.
  final String? code;

  /// 서버가 내려준 오류 메시지(본문의 `detail`). 없으면 null.
  final String? message;

  /// 상태 코드가 400–499인지. 요청이 잘못된 실패입니다.
  bool get isClientError => statusCode >= 400 && statusCode < 500;

  /// 상태 코드가 500–599인지. 서버 쪽 실패입니다.
  bool get isServerError => statusCode >= 500 && statusCode < 600;

  @override
  String toString() =>
      'HttpStatusException($statusCode, code: $code, message: $message)';
}

/// 응답을 받지 못한 실패(연결 끊김, 시간 초과 등).
class NetworkException extends RequestFailedException {
  /// [NetworkException]을 생성합니다.
  const NetworkException({this.cause});

  /// 원인이 된 예외.
  final Object? cause;

  @override
  String toString() => 'NetworkException($cause)';
}
