/// 응답이 왔으나 계약을 어긴 개발 결함.
///
/// `RequestFailedException`이 아닙니다(ADR-0004). 같은 조직이 운영하는
/// 백엔드와 클라이언트 중 한쪽의 결함이므로 예상된 실패로 잡지 않고, 던지는
/// 쪽이 던지기 전에 [ErrorReporter]로 보고합니다.
class ResponseContractError extends Error {
  /// [ResponseContractError]를 생성합니다.
  ResponseContractError(this.message);

  /// 어떤 계약이 어긋났는지 설명하는 메시지.
  final String message;

  @override
  String toString() => 'ResponseContractError($message)';
}

/// 오류 추적 도구로 오류를 보고하는 함수.
///
/// 패키지는 [ResponseContractError]만 던지기 전에 보고합니다. 어떤 요청
/// 실패를 보고할지는 앱이 정합니다.
typedef ErrorReporter = void Function(Object error, StackTrace stackTrace);
