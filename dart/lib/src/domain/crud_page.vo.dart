/// Generic CRUD 목록 조회 결과 값 객체 (페이지 번호 기반).
///
/// 커서 기반인 `PaginationResult`와 달리 전체 개수([total])를 포함하므로
/// 관리자 화면의 페이지 이동·개수 표시에 사용할 수 있습니다.
class CrudPage<T> {
  /// [CrudPage]를 생성합니다.
  const CrudPage({
    required this.items,
    required this.total,
    required this.page,
    required this.pageSize,
  });

  /// 현재 페이지의 아이템 목록.
  final List<T> items;

  /// 필터 조건에 맞는 전체 아이템 수.
  final int total;

  /// 현재 페이지 번호 (1부터 시작).
  final int page;

  /// 요청한 페이지당 아이템 수.
  final int pageSize;

  /// 아이템 타입을 [mapper]로 변환한 새 페이지를 반환합니다.
  CrudPage<R> map<R>(R Function(T) mapper) {
    return CrudPage<R>(
      items: items.map(mapper).toList(),
      total: total,
      page: page,
      pageSize: pageSize,
    );
  }
}
