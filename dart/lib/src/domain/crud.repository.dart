import 'package:aioia_core/src/domain/crud.entity.dart';
import 'package:aioia_core/src/domain/crud_delete_result.vo.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';

/// 백엔드 `BaseCrudRouter` 리소스를 위한 Generic Repository 인터페이스.
///
/// 관리자 화면처럼 동작이 CRUD뿐인 리소스에 사용합니다. 도메인 동작이 더
/// 필요하면 이 인터페이스를 `implements`한 기능별 인터페이스에 메서드를
/// 추가하세요.
///
/// - [TEntity]: 도메인 엔티티 ([CrudEntity] 구현)
/// - [TCreate]: 생성 입력
/// - [TUpdate]: 부분 수정 입력
abstract interface class ICrudRepository<
  TEntity extends CrudEntity,
  TCreate,
  TUpdate
> {
  /// 목록을 페이지 단위로 조회합니다.
  Future<CrudPage<TEntity>> getList([
    CrudListParams params = const CrudListParams(),
  ]);

  /// [id]에 해당하는 항목을 조회합니다.
  Future<TEntity> getOne(String id);

  /// [ids]에 해당하는 항목을 모두 조회합니다 ([ids] 순서).
  Future<List<TEntity>> getMany(List<String> ids);

  /// 새 항목을 생성합니다.
  Future<TEntity> create(TCreate input);

  /// [id]에 해당하는 항목을 부분 수정합니다.
  Future<TEntity> update(String id, TUpdate input);

  /// [id]에 해당하는 항목을 삭제하고 서버가 돌려준 삭제 결과를 반환합니다.
  Future<CrudDeleteResult> delete(String id);
}
