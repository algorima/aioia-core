/// 서버가 `{"detail": {"code": ...}}`로 내려 주는 공용 오류 코드.
///
/// Python `aioia_core/errors/error_codes.py`, TypeScript `errors/codes.ts`와
/// 같은 16개다. 앱 전용 코드는 각 앱이 따로 둔다.
abstract final class ErrorCodes {
  // 인증·인가
  static const unauthorized = 'UNAUTHORIZED';
  static const forbidden = 'FORBIDDEN';
  static const invalidToken = 'INVALID_TOKEN';
  static const tokenExpired = 'TOKEN_EXPIRED';
  static const jwtSecretNotConfigured = 'JWT_SECRET_NOT_CONFIGURED';

  // 검증·요청
  static const validationError = 'VALIDATION_ERROR';
  static const invalidJson = 'INVALID_JSON';
  static const missingRequiredField = 'MISSING_REQUIRED_FIELD';
  static const invalidQueryParams = 'INVALID_QUERY_PARAMS';

  // 리소스 관리
  static const resourceNotFound = 'RESOURCE_NOT_FOUND';
  static const resourceCreationFailed = 'RESOURCE_CREATION_FAILED';
  static const resourceUpdateFailed = 'RESOURCE_UPDATE_FAILED';
  static const resourceDeleteFailed = 'RESOURCE_DELETE_FAILED';

  // 시스템·서버
  static const internalServerError = 'INTERNAL_SERVER_ERROR';
  static const databaseError = 'DATABASE_ERROR';
  static const externalServiceError = 'EXTERNAL_SERVICE_ERROR';

  /// 16개 전체. 테스트가 이 목록을 Python·TypeScript 정의와 비교한다.
  static const all = <String>[
    unauthorized,
    forbidden,
    invalidToken,
    tokenExpired,
    jwtSecretNotConfigured,
    validationError,
    invalidJson,
    missingRequiredField,
    invalidQueryParams,
    resourceNotFound,
    resourceCreationFailed,
    resourceUpdateFailed,
    resourceDeleteFailed,
    internalServerError,
    databaseError,
    externalServiceError,
  ];
}
