import 'package:aioia_core/src/domain/crud_sort_order.enum.dart';

/// Generic CRUD 목록 조회 정렬 값 객체.
class CrudSort {
  /// [field]를 [order] 방향으로 정렬하는 조건을 생성합니다.
  const CrudSort({required this.field, this.order = CrudSortOrder.asc});

  /// 정렬 대상 필드명 (camelCase).
  final String field;

  /// 정렬 방향.
  final CrudSortOrder order;
}
