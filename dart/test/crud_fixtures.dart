import 'package:aioia_core/src/data/crud.remote_data_source.dart';
import 'package:aioia_core/src/domain/crud.entity.dart';
import 'package:aioia_core/src/domain/crud.repository.dart';
import 'package:aioia_core/src/http/crud_http_client.dart';
import 'package:mocktail/mocktail.dart';

/// Generic CRUD 테스트용 응답 DTO.
class TestItemDto {
  /// [TestItemDto]를 생성합니다.
  const TestItemDto({required this.id, required this.name});

  /// JSON에서 [TestItemDto]를 생성합니다.
  factory TestItemDto.fromJson(Map<String, dynamic> json) {
    return TestItemDto(id: json['id'] as String, name: json['name'] as String);
  }

  /// ID.
  final String id;

  /// 이름.
  final String name;
}

/// Generic CRUD 테스트용 엔티티.
class TestItem implements CrudEntity {
  /// [TestItem]을 생성합니다.
  const TestItem({required this.id, required this.name});

  @override
  final String id;

  /// 이름.
  final String name;

  static final _timestamp = DateTime.utc(2026);

  @override
  DateTime get createdAt => _timestamp;

  @override
  DateTime get updatedAt => _timestamp;

  @override
  bool operator ==(Object other) =>
      other is TestItem && other.id == id && other.name == name;

  @override
  int get hashCode => Object.hash(id, name);
}

/// Generic CRUD 테스트용 생성/수정 입력.
class TestItemInput {
  /// [TestItemInput]을 생성합니다.
  const TestItemInput({required this.name});

  /// 이름.
  final String name;
}

/// Mock Generic CRUD HTTP 포트.
class MockCrudHttpClient extends Mock implements CrudHttpClient {}

/// Mock Generic CRUD 원격 데이터소스.
class MockCrudRemoteDataSource extends Mock
    implements ICrudRemoteDataSource<TestItemDto> {}

/// Mock Generic CRUD Repository.
class MockCrudRepository extends Mock
    implements ICrudRepository<TestItem, TestItemInput, TestItemInput> {}
