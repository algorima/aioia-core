import 'package:aioia_core/src/data/crud.repository.dart';
import 'package:aioia_core/src/domain/crud_delete_result.vo.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';
import 'package:test/test.dart';
import 'package:mocktail/mocktail.dart';

import '../crud_fixtures.dart';

void main() {
  late MockCrudRemoteDataSource mockRemoteDataSource;
  late CrudRepository<TestItemDto, TestItem, TestItemInput, TestItemInput>
  repository;

  const dto = TestItemDto(id: '1', name: 'A');
  const entity = TestItem(id: '1', name: 'A');

  setUpAll(() {
    registerFallbackValue(const CrudListParams());
  });

  setUp(() {
    mockRemoteDataSource = MockCrudRemoteDataSource();
    repository = CrudRepository(
      remoteDataSource: mockRemoteDataSource,
      toEntity: (dto) => TestItem(id: dto.id, name: dto.name),
      toCreateBody: (input) => {'name': input.name},
      toUpdateBody: (input) => {'name': input.name, 'partial': true},
    );
  });

  group('getList', () {
    test('DTO 페이지를 Entity 페이지로 매핑하고 메타데이터를 유지한다', () async {
      // Given
      const params = CrudListParams(page: 2, pageSize: 5);
      when(() => mockRemoteDataSource.getList(any())).thenAnswer(
        (_) async => const CrudPage<TestItemDto>(
          items: [dto],
          total: 6,
          page: 2,
          pageSize: 5,
        ),
      );

      // When
      final page = await repository.getList(params);

      // Then
      expect(page.items, [entity]);
      expect(page.total, 6);
      expect(page.page, 2);
      expect(page.pageSize, 5);
      verify(() => mockRemoteDataSource.getList(params)).called(1);
    });

    test('파라미터를 생략하면 기본 파라미터로 조회한다', () async {
      // Given
      when(() => mockRemoteDataSource.getList(any())).thenAnswer(
        (_) async => const CrudPage<TestItemDto>(
          items: [],
          total: 0,
          page: 1,
          pageSize: 10,
        ),
      );

      // When
      await repository.getList();

      // Then
      final params =
          verify(
                () => mockRemoteDataSource.getList(captureAny()),
              ).captured.single
              as CrudListParams;
      expect(params.page, 1);
      expect(params.pageSize, 10);
    });
  });

  test('getOne은 DTO를 Entity로 변환한다', () async {
    // Given
    when(() => mockRemoteDataSource.getOne('1')).thenAnswer((_) async => dto);

    // When & Then
    expect(await repository.getOne('1'), entity);
  });

  test('create는 입력을 생성 body로 변환해 전달한다', () async {
    // Given
    when(
      () => mockRemoteDataSource.create({'name': 'A'}),
    ).thenAnswer((_) async => dto);

    // When & Then
    expect(await repository.create(const TestItemInput(name: 'A')), entity);
  });

  test('update는 입력을 수정 body로 변환해 전달한다', () async {
    // Given
    when(
      () => mockRemoteDataSource.update('1', {'name': 'A', 'partial': true}),
    ).thenAnswer((_) async => dto);

    // When & Then
    expect(
      await repository.update('1', const TestItemInput(name: 'A')),
      entity,
    );
  });

  test('delete는 데이터소스에 위임한다', () async {
    // Given
    const result = CrudDeleteResult(id: '1', type: 'items');
    when(
      () => mockRemoteDataSource.delete('1'),
    ).thenAnswer((_) async => result);

    // When
    final deleted = await repository.delete('1');

    // Then
    expect(deleted, result);
    verify(() => mockRemoteDataSource.delete('1')).called(1);
  });

  test('getMany는 데이터소스 결과를 엔티티로 바꿔 순서대로 반환한다', () async {
    // Given
    when(
      () => mockRemoteDataSource.getMany(['1']),
    ).thenAnswer((_) async => [dto]);

    // When & Then
    expect(await repository.getMany(['1']), [entity]);
  });

  test('데이터소스 예외가 전파된다', () async {
    // Given
    when(
      () => mockRemoteDataSource.getOne(any()),
    ).thenThrow(Exception('error'));

    // When & Then
    expect(() => repository.getOne('1'), throwsException);
  });
}
