/// Generic CRUD 목록 조회에서 사용하는 필터 연산자.
///
/// 백엔드 `aioia_core`의 `FilterOperator`/`ConditionalOperator`와 1:1로
/// 대응합니다. 직렬화 문자열은 데이터 레이어에서 변환합니다.
enum CrudFilterOperator {
  /// 같음 (`eq`).
  equals,

  /// 같지 않음 (`ne`).
  notEquals,

  /// 부분 문자열 포함 (`contains`).
  contains,

  /// 초과 (`gt`).
  greaterThan,

  /// 이상 (`gte`).
  greaterThanOrEqual,

  /// 미만 (`lt`).
  lessThan,

  /// 이하 (`lte`).
  lessThanOrEqual,

  /// 목록 중 하나와 일치 (`in`).
  isIn,

  /// 값이 null (`null`).
  isNull,

  /// 값이 null이 아님 (`nnull`).
  isNotNull,

  /// 하위 필터 중 하나라도 만족 (`or`).
  or,

  /// 하위 필터를 모두 만족 (`and`).
  and,
}
