/// 요청 실패를 모두 묶는 예외의 뿌리.
///
/// aioia-core ADR-0001대로 요청 실패는 [ApiException], [NetworkException],
/// [InvalidResponseException] 셋뿐이고, 호출처는 "이 타입이면 예상된 실패로
/// 처리하고, 아니면 버그로 다시 던진다"로 가릅니다.
sealed class ApiRequestException implements Exception {
  /// [ApiRequestException]을 생성합니다.
  const ApiRequestException();
}

/// 서버가 2xx가 아닌 응답을 돌려준 실패.
class ApiException extends ApiRequestException {
  /// [ApiException]을 생성합니다.
  const ApiException({required this.status, this.code, this.detail});

  /// 오류 응답 본문에서 [ApiException]을 만듭니다.
  ///
  /// 백엔드는 `{"detail": {"detail": <메시지>, "code": <코드>}}` 중첩 형태와
  /// `{"detail": <메시지>, "code": <코드>}` 최상위 형태(예: 크레딧 충전 409)로
  /// 오류를 내려 줍니다. 해석할 수 없는 부분은 null로 둡니다.
  factory ApiException.fromResponse(int? status, Object? body) {
    String? code;
    String? detail;
    if (body is Map<String, dynamic>) {
      final nested = body['detail'];
      final error = nested is Map<String, dynamic> ? nested : body;
      final rawCode = error['code'];
      final rawDetail = error['detail'];
      code = rawCode is String ? rawCode : null;
      detail = rawDetail is String ? rawDetail : null;
    }
    return ApiException(status: status ?? 0, code: code, detail: detail);
  }

  /// HTTP 상태 코드. 알 수 없으면 0.
  final int status;

  /// 서버가 내려준 오류 코드 (예: `RESOURCE_NOT_FOUND`).
  final String? code;

  /// 서버가 내려준 오류 메시지.
  final String? detail;

  @override
  String toString() => 'ApiException($status, code: $code, detail: $detail)';
}

/// 응답을 받지 못한 실패(연결 끊김, 시간 초과, 취소 등).
class NetworkException extends ApiRequestException {
  /// [NetworkException]을 생성합니다.
  const NetworkException({this.cause});

  /// 원인이 된 예외.
  final Object? cause;

  @override
  String toString() => 'NetworkException($cause)';
}

/// 응답은 왔으나 계약(봉투 모양)을 어긴 실패.
///
/// 서버 스키마가 바뀌었다는 신호지만 예상된 요청 실패라 호출처가 다른 요청
/// 실패와 같이 처리합니다.
class InvalidResponseException extends ApiRequestException {
  /// [InvalidResponseException]을 생성합니다.
  const InvalidResponseException(this.message);

  /// 어떤 계약이 어긋났는지 설명하는 메시지.
  final String message;

  @override
  String toString() => 'InvalidResponseException($message)';
}

/// 오류 추적 도구로 오류를 보고하는 함수.
///
/// 어떤 실패를 보고할지는 패키지가 정하지 않고, 데이터 소스는 계약 위반
/// ([InvalidResponseException])만 던지기 전에 보고합니다.
typedef ErrorReporter = void Function(Object error, StackTrace stackTrace);
