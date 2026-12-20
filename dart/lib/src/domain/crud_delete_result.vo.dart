/// Generic CRUD 삭제 결과 값 객체.
///
/// 삭제 사실만 담는 값 객체. 삭제된 엔티티는 담지 않습니다.
///
/// 기본 `BaseCrudRouter`의 DELETE 스텁(`{data: {id, type, metadata}}`)이면 그
/// 값을 옮기고, 삭제 라우트를 재정의한 리소스(엔티티 200, 204)는 요청한 id와
/// 리소스 이름으로 채웁니다.
class CrudDeleteResult {
  /// [CrudDeleteResult]를 생성합니다.
  const CrudDeleteResult({
    required this.id,
    required this.type,
    this.deletedAt,
  });

  /// 삭제된 항목 ID.
  final String id;

  /// 리소스 이름 (예: `companions`).
  final String type;

  /// 서버가 기록한 삭제 시각. 응답에 없으면 null.
  final DateTime? deletedAt;
}
