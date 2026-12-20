import 'package:aioia_core/src/domain/crud_filter_operator.enum.dart';

/// Generic CRUD 목록 조회 필터 값 객체.
///
/// 단일 필드 조건(`CrudFilter(field: 'status', ...)`)과
/// 조건 묶음(`CrudFilter.or([...])`, `CrudFilter.and([...])`)을 모두 표현합니다.
class CrudFilter {
  /// 단일 필드 조건 필터를 생성합니다.
  ///
  /// [CrudFilterOperator.isNull]/[CrudFilterOperator.isNotNull]만 [value]를
  /// 생략할 수 있습니다. null 비교는 값 없는 `eq`가 되지 않도록 이 두 연산자를
  /// 쓰세요. 조건 묶음은 [CrudFilter.or]/[CrudFilter.and]를 사용하세요.
  const CrudFilter({
    required String this.field,
    required this.operator,
    this.value,
  }) : assert(
         operator != CrudFilterOperator.or &&
             operator != CrudFilterOperator.and,
         'Use CrudFilter.or / CrudFilter.and for conditional filters.',
       ),
       assert(
         value != null ||
             operator == CrudFilterOperator.isNull ||
             operator == CrudFilterOperator.isNotNull,
         'value is required unless operator is isNull/isNotNull.',
       ),
       filters = const [];

  /// 하위 필터 중 하나라도 만족하는 조건 묶음을 생성합니다.
  const CrudFilter.or(this.filters)
    : field = null,
      operator = CrudFilterOperator.or,
      value = null;

  /// 하위 필터를 모두 만족하는 조건 묶음을 생성합니다.
  const CrudFilter.and(this.filters)
    : field = null,
      operator = CrudFilterOperator.and,
      value = null;

  /// 필터 대상 필드명 (camelCase). 조건 묶음이면 null입니다.
  final String? field;

  /// 필터 연산자.
  final CrudFilterOperator operator;

  /// 비교 값. [CrudFilterOperator.isIn]이면 [List]를 전달합니다.
  final Object? value;

  /// 조건 묶음의 하위 필터 목록. 단일 필드 조건이면 비어 있습니다.
  final List<CrudFilter> filters;

  /// 조건 묶음(`or`/`and`) 여부.
  bool get isConditional => field == null;
}
