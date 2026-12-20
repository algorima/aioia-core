import 'dart:convert';

import 'package:aioia_core/src/data/crud.remote_data_source.dart';
import 'package:aioia_core/src/domain/crud_delete_result.vo.dart';
import 'package:aioia_core/src/domain/crud_filter.vo.dart';
import 'package:aioia_core/src/domain/crud_filter_operator.enum.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';
import 'package:aioia_core/src/errors/api_request.exception.dart';
import 'package:aioia_core/src/http/crud_http_client.dart';

/// [CrudHttpClient] 기반 Generic CRUD 원격 데이터소스 구현체.
///
/// aioia-core 목록 API 규격(`current`, `pageSize`, `sort`, `filters`,
/// `{data, total}` 응답)을 따릅니다.
///
/// 백엔드가 aioia-core 3.0 미만이면 기본 `BaseCrudRouter` 목록 라우트가
/// `pageSize`를 무시하므로, 그런 리소스에는 아직 쓸 수 없습니다(조회 시
/// `_checkPageSize`가 [StateError]로 실패). AIdol 라우터처럼 목록 라우트에서
/// `pageSize`를 받는 리소스에는 쓸 수 있습니다.
///
/// ```dart
/// final companionRelationshipRemoteDataSourceProvider =
///     Provider<ICrudRemoteDataSource<CompanionRelationshipResponseDto>>(
///       (ref) => CrudApiRemoteDataSource(
///         httpClient: ref.watch(crudHttpClientProvider),
///         resourcePath: '/api/v2/aidol/companion-relationships',
///         fromJson: CompanionRelationshipResponseDto.fromJson,
///       ),
///     );
/// ```
class CrudApiRemoteDataSource<TDto> implements ICrudRemoteDataSource<TDto> {
  /// [CrudApiRemoteDataSource]를 생성합니다.
  ///
  /// [resourcePath]는 리소스 목록 경로입니다 (예: `/api/v2/studios`).
  /// [errorReporter]는 응답이 계약을 어겼을 때 [InvalidResponseException]을
  /// 던지기 전에 호출됩니다.
  const CrudApiRemoteDataSource({
    required CrudHttpClient httpClient,
    required String resourcePath,
    required TDto Function(Map<String, dynamic>) fromJson,
    ErrorReporter? errorReporter,
  }) : _httpClient = httpClient,
       _resourcePath = resourcePath,
       _fromJson = fromJson,
       _errorReporter = errorReporter;

  final CrudHttpClient _httpClient;
  final String _resourcePath;
  final TDto Function(Map<String, dynamic>) _fromJson;
  final ErrorReporter? _errorReporter;

  String _itemPath(String id) => '$_resourcePath/${Uri.encodeComponent(id)}';

  /// 계약 위반을 보고하고 [InvalidResponseException]을 던집니다.
  Never _invalid(String message) {
    final error = InvalidResponseException('$_resourcePath: $message');
    final reporter = _errorReporter;
    if (reporter != null) reporter(error, StackTrace.current);
    throw error;
  }

  /// 응답 본문이 `{data: {...}}`인지 확인하고 `data`를 돌려줍니다.
  Map<String, dynamic> _readItem(Object? body) {
    if (body is Map<String, dynamic>) {
      final data = body['data'];
      if (data is Map<String, dynamic>) return data;
    }
    return _invalid('expected {data: object} but got ${body.runtimeType}');
  }

  @override
  Future<CrudPage<TDto>> getList(CrudListParams params) async {
    final body = await _httpClient.get(
      _resourcePath,
      query: _toQueryParameters(params),
    );
    if (body is! Map<String, dynamic>) {
      _invalid('expected {data: list, total: int} but got ${body.runtimeType}');
    }
    final data = body['data'];
    final total = body['total'];
    if (data is! List<dynamic> || total is! int) {
      _invalid('expected {data: list, total: int}');
    }
    _checkPageSize(params, itemCount: data.length, total: total);
    return CrudPage<TDto>(
      items: data.map(_itemFromJson).toList(),
      total: total,
      page: params.page,
      pageSize: params.pageSize,
    );
  }

  TDto _itemFromJson(dynamic item) {
    if (item is! Map<String, dynamic>) {
      _invalid('list item is ${item.runtimeType}, not an object');
    }
    return _fromJson(item);
  }

  /// 응답에는 `data`와 `total`만 있어 서버가 실제로 적용한 페이지 크기를 알 수
  /// 없습니다. 그래서 [CrudPage.page]/[CrudPage.pageSize]는 요청 값으로 채우고,
  /// 서버가 요청한 `pageSize`를 따르지 않았다면(마지막 페이지가 아닌데 개수가
  /// 다름) 이후 페이지 계산이 모두 틀어지므로 즉시 실패합니다.
  void _checkPageSize(
    CrudListParams params, {
    required int itemCount,
    required int total,
  }) {
    final isLastPage = (params.page - 1) * params.pageSize + itemCount >= total;
    final honored =
        itemCount == params.pageSize ||
        (itemCount < params.pageSize && isLastPage);
    if (!honored) {
      throw StateError(
        '$_resourcePath ignored pageSize=${params.pageSize}: '
        'page ${params.page} returned $itemCount of $total items.',
      );
    }
  }

  @override
  Future<TDto> getOne(String id) async {
    return _fromJson(_readItem(await _httpClient.get(_itemPath(id))));
  }

  @override
  Future<List<TDto>> getMany(List<String> ids) {
    return Future.wait(ids.map(getOne));
  }

  @override
  Future<TDto> create(Map<String, dynamic> body) async {
    return _fromJson(_readItem(await _httpClient.post(_resourcePath, body)));
  }

  @override
  Future<TDto> update(String id, Map<String, dynamic> body) async {
    return _fromJson(_readItem(await _httpClient.patch(_itemPath(id), body)));
  }

  /// 항목을 삭제합니다.
  ///
  /// `BaseCrudRouter`는 `{data: {id, type, metadata}}` 삭제 스텁을 돌려주지만,
  /// 컴패니언(그룹에서 제외한 엔티티 반환)과 관계성(204, 본문 없음)처럼 삭제
  /// 라우트를 재정의한 리소스가 있습니다. 2xx면 삭제된 것이므로 스텁 모양이
  /// 아닌 본문은 요청한 id와 리소스 이름으로 결과를 만듭니다.
  @override
  Future<CrudDeleteResult> delete(String id) async {
    final body = await _httpClient.delete(_itemPath(id));
    final data = body is Map<String, dynamic> ? body['data'] : null;
    final deletedId = data is Map<String, dynamic> ? data['id'] : null;
    final type = data is Map<String, dynamic> ? data['type'] : null;
    if (data is! Map<String, dynamic> ||
        deletedId is! String ||
        type is! String) {
      return CrudDeleteResult(id: id, type: _resourceName);
    }
    final metadata = data['metadata'];
    final deletedAt = metadata is Map<String, dynamic>
        ? metadata['deletedAt']
        : null;
    return CrudDeleteResult(
      id: deletedId,
      type: type,
      deletedAt: deletedAt is String ? DateTime.tryParse(deletedAt) : null,
    );
  }

  String get _resourceName => _resourcePath.split('/').last;

  Map<String, dynamic> _toQueryParameters(CrudListParams params) {
    return {
      'current': params.page,
      'pageSize': params.pageSize,
      if (params.sorts.isNotEmpty)
        'sort': jsonEncode([
          for (final sort in params.sorts) [sort.field, sort.order.name],
        ]),
      if (params.filters.isNotEmpty)
        'filters': jsonEncode(params.filters.map(_filterToJson).toList()),
    };
  }

  Map<String, dynamic> _filterToJson(CrudFilter filter) {
    if (filter.isConditional) {
      return {
        'operator': _operatorToJson(filter.operator),
        'value': filter.filters.map(_filterToJson).toList(),
      };
    }
    return {
      'field': filter.field,
      'operator': _operatorToJson(filter.operator),
      if (filter.value != null) 'value': filter.value,
    };
  }

  String _operatorToJson(CrudFilterOperator operator) {
    return switch (operator) {
      CrudFilterOperator.equals => 'eq',
      CrudFilterOperator.notEquals => 'ne',
      CrudFilterOperator.contains => 'contains',
      CrudFilterOperator.greaterThan => 'gt',
      CrudFilterOperator.greaterThanOrEqual => 'gte',
      CrudFilterOperator.lessThan => 'lt',
      CrudFilterOperator.lessThanOrEqual => 'lte',
      CrudFilterOperator.isIn => 'in',
      CrudFilterOperator.isNull => 'null',
      CrudFilterOperator.isNotNull => 'nnull',
      CrudFilterOperator.or => 'or',
      CrudFilterOperator.and => 'and',
    };
  }
}
