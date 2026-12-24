import 'package:aioia_core/src/domain/crud_filter.vo.dart';
import 'package:aioia_core/src/domain/crud_sort.vo.dart';

/// Generic CRUD 목록 조회 파라미터 값 객체 (페이지 번호 기반).
class CrudListParams {
  /// [CrudListParams]를 생성합니다.
  ///
  /// [page]는 1부터 시작하며, [pageSize]는 백엔드 제한(1~100)을 따릅니다.
  const CrudListParams({
    this.page = 1,
    this.pageSize = 10,
    this.sorts = const [],
    this.filters = const [],
  }) : assert(page >= 1, 'page must be >= 1'),
       assert(
         pageSize >= 1 && pageSize <= 100,
         'pageSize must be between 1 and 100',
       );

  /// 조회할 페이지 번호 (1부터 시작).
  final int page;

  /// 페이지당 아이템 수.
  final int pageSize;

  /// 정렬 조건 목록 (앞쪽이 우선).
  final List<CrudSort> sorts;

  /// 필터 조건 목록 (모두 AND로 결합).
  final List<CrudFilter> filters;

  /// 일부 값을 바꾼 새 인스턴스를 반환합니다.
  CrudListParams copyWith({
    int? page,
    int? pageSize,
    List<CrudSort>? sorts,
    List<CrudFilter>? filters,
  }) {
    return CrudListParams(
      page: page ?? this.page,
      pageSize: pageSize ?? this.pageSize,
      sorts: sorts ?? this.sorts,
      filters: filters ?? this.filters,
    );
  }
}
