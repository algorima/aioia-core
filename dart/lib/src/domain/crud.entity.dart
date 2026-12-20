/// Generic CRUD로 다루는 엔티티가 구현해야 하는 최소 인터페이스.
///
/// 레거시 `BaseRecord`와 달리 `toJson()`은 요구하지 않습니다. JSON 매핑은
/// DTO가 담당하기 때문입니다 (`docs/ARCHITECTURE.md`).
abstract interface class CrudEntity {
  /// 리소스 ID.
  String get id;

  /// 생성 시각.
  DateTime get createdAt;

  /// 마지막 수정 시각.
  DateTime get updatedAt;
}
