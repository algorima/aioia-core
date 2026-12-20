import 'package:aioia_core/src/data/crud.remote_data_source.dart';
import 'package:aioia_core/src/domain/crud.entity.dart';
import 'package:aioia_core/src/domain/crud.repository.dart';
import 'package:aioia_core/src/domain/crud_delete_result.vo.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';

/// [ICrudRepository]의 Generic 구현체.
///
/// DTO → Entity 변환과 입력 → 요청 body 변환만 함수로 주입받으므로,
/// CRUD뿐인 리소스는 클래스를 새로 만들지 않고 Provider에서 바로 조립할 수
/// 있습니다. 도메인 메서드가 더 필요하면 상속해서 추가하세요.
///
/// ```dart
/// final studioRepositoryProvider =
///     Provider<ICrudRepository<StudioEntity, StudioCreate, StudioUpdate>>(
///       (ref) => CrudRepository(
///         remoteDataSource: ref.watch(studioRemoteDataSourceProvider),
///         toEntity: (dto) => dto.toEntity(),
///         toCreateBody: (input) => input.toJson(),
///         toUpdateBody: (input) => input.toJson(),
///       ),
///     );
/// ```
class CrudRepository<TDto, TEntity extends CrudEntity, TCreate, TUpdate>
    implements ICrudRepository<TEntity, TCreate, TUpdate> {
  /// [CrudRepository]를 생성합니다.
  const CrudRepository({
    required ICrudRemoteDataSource<TDto> remoteDataSource,
    required TEntity Function(TDto) toEntity,
    required Map<String, dynamic> Function(TCreate) toCreateBody,
    required Map<String, dynamic> Function(TUpdate) toUpdateBody,
  }) : _remoteDataSource = remoteDataSource,
       _toEntity = toEntity,
       _toCreateBody = toCreateBody,
       _toUpdateBody = toUpdateBody;

  final ICrudRemoteDataSource<TDto> _remoteDataSource;
  final TEntity Function(TDto) _toEntity;
  final Map<String, dynamic> Function(TCreate) _toCreateBody;
  final Map<String, dynamic> Function(TUpdate) _toUpdateBody;

  @override
  Future<CrudPage<TEntity>> getList([
    CrudListParams params = const CrudListParams(),
  ]) async {
    final page = await _remoteDataSource.getList(params);
    return page.map(_toEntity);
  }

  @override
  Future<TEntity> getOne(String id) async {
    return _toEntity(await _remoteDataSource.getOne(id));
  }

  @override
  Future<List<TEntity>> getMany(List<String> ids) async {
    final dtos = await _remoteDataSource.getMany(ids);
    return dtos.map(_toEntity).toList();
  }

  @override
  Future<TEntity> create(TCreate input) async {
    return _toEntity(await _remoteDataSource.create(_toCreateBody(input)));
  }

  @override
  Future<TEntity> update(String id, TUpdate input) async {
    return _toEntity(await _remoteDataSource.update(id, _toUpdateBody(input)));
  }

  @override
  Future<CrudDeleteResult> delete(String id) => _remoteDataSource.delete(id);
}
