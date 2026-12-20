import 'package:aioia_core/src/domain/crud_delete_result.vo.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';

/// 백엔드 `BaseCrudRouter` 리소스를 위한 Generic 원격 데이터소스 인터페이스.
///
/// [TDto]는 리소스의 응답 DTO입니다.
abstract interface class ICrudRemoteDataSource<TDto> {
  /// `GET /{resource}`로 목록을 조회합니다.
  Future<CrudPage<TDto>> getList(CrudListParams params);

  /// `GET /{resource}/{id}`로 단건을 조회합니다.
  Future<TDto> getOne(String id);

  /// [ids]의 단건을 모두 조회합니다. 서버에 일괄 조회 API가 없어 단건
  /// 조회를 [ids] 순서대로 나란히 보내며, 하나라도 실패하면 실패합니다.
  Future<List<TDto>> getMany(List<String> ids);

  /// `POST /{resource}`로 항목을 생성합니다.
  Future<TDto> create(Map<String, dynamic> body);

  /// `PATCH /{resource}/{id}`로 항목을 부분 수정합니다.
  Future<TDto> update(String id, Map<String, dynamic> body);

  /// `DELETE /{resource}/{id}`로 항목을 삭제합니다.
  Future<CrudDeleteResult> delete(String id);
}
