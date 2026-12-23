import 'dart:convert';

import 'package:aioia_core/src/data/crud_api.remote_data_source.dart';
import 'package:aioia_core/src/domain/crud_filter.vo.dart';
import 'package:aioia_core/src/domain/crud_filter_operator.enum.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_sort.vo.dart';
import 'package:aioia_core/src/domain/crud_sort_order.enum.dart';
import 'package:aioia_core/src/errors/request_failed.exception.dart';
import 'package:aioia_core/src/errors/response_contract.error.dart';
import 'package:test/test.dart';
import 'package:mocktail/mocktail.dart';

import '../crud_fixtures.dart';

void main() {
  late MockCrudHttpClient mockHttp;
  late List<Object> reported;
  late CrudApiRemoteDataSource<TestItemDto> dataSource;

  const resourcePath = '/api/v2/items';

  setUp(() {
    mockHttp = MockCrudHttpClient();
    reported = [];
    dataSource = CrudApiRemoteDataSource<TestItemDto>(
      httpClient: mockHttp,
      errorReporter: (error, _) => reported.add(error),
      resourcePath: resourcePath,
      fromJson: TestItemDto.fromJson,
    );
  });

  group('getList', () {
    void stubList(Map<String, dynamic> body) {
      when(
        () => mockHttp.get(any(), query: any(named: 'query')),
      ).thenAnswer((_) async => body);
    }

    Map<String, dynamic> capturedQuery() {
      return verify(
            () => mockHttp.get(resourcePath, query: captureAny(named: 'query')),
          ).captured.single
          as Map<String, dynamic>;
    }

    test('data/total 응답을 CrudPage로 파싱한다', () async {
      // Given
      stubList({
        'data': [
          {'id': '1', 'name': 'A'},
          {'id': '2', 'name': 'B'},
        ],
        'total': 25,
      });

      // When
      final page = await dataSource.getList(
        const CrudListParams(page: 2, pageSize: 2),
      );

      // Then
      expect(page.items.map((e) => e.id), ['1', '2']);
      expect(page.total, 25);
      expect(page.page, 2);
      expect(page.pageSize, 2);
    });

    test('페이지 파라미터를 aioia-core 목록 규격 이름(current, pageSize)으로 전송한다', () async {
      // Given
      stubList({'data': <dynamic>[], 'total': 0});

      // When
      await dataSource.getList(const CrudListParams(page: 3, pageSize: 20));

      // Then
      final query = capturedQuery();
      expect(query['current'], 3);
      expect(query['pageSize'], 20);
      expect(query.containsKey('page_size'), isFalse);
      expect(query.containsKey('sort'), isFalse);
      expect(query.containsKey('filters'), isFalse);
    });

    test('정렬 조건을 [[field, order]] JSON으로 전송한다', () async {
      // Given
      stubList({'data': <dynamic>[], 'total': 0});

      // When
      await dataSource.getList(
        const CrudListParams(
          sorts: [
            CrudSort(field: 'createdAt', order: CrudSortOrder.desc),
            CrudSort(field: 'name'),
          ],
        ),
      );

      // Then
      final sort = jsonDecode(capturedQuery()['sort'] as String);
      expect(sort, [
        ['createdAt', 'desc'],
        ['name', 'asc'],
      ]);
    });

    test('필터를 백엔드 연산자 문자열로 변환하여 JSON으로 전송한다', () async {
      // Given
      stubList({'data': <dynamic>[], 'total': 0});

      // When
      await dataSource.getList(
        const CrudListParams(
          filters: [
            CrudFilter(
              field: 'status',
              operator: CrudFilterOperator.isIn,
              value: ['ACTIVE', 'PENDING'],
            ),
            CrudFilter(field: 'deletedAt', operator: CrudFilterOperator.isNull),
            CrudFilter.or([
              CrudFilter(
                field: 'name',
                operator: CrudFilterOperator.contains,
                value: 'alpha',
              ),
              CrudFilter(
                field: 'score',
                operator: CrudFilterOperator.greaterThanOrEqual,
                value: 10,
              ),
            ]),
          ],
        ),
      );

      // Then
      final filters = jsonDecode(capturedQuery()['filters'] as String);
      expect(filters, [
        {
          'field': 'status',
          'operator': 'in',
          'value': ['ACTIVE', 'PENDING'],
        },
        {'field': 'deletedAt', 'operator': 'null'},
        {
          'operator': 'or',
          'value': [
            {'field': 'name', 'operator': 'contains', 'value': 'alpha'},
            {'field': 'score', 'operator': 'gte', 'value': 10},
          ],
        },
      ]);
    });

    test('모든 필터 연산자를 백엔드 문자열로 변환한다', () async {
      // Given
      stubList({'data': <dynamic>[], 'total': 0});
      const expected = {
        CrudFilterOperator.equals: 'eq',
        CrudFilterOperator.notEquals: 'ne',
        CrudFilterOperator.contains: 'contains',
        CrudFilterOperator.greaterThan: 'gt',
        CrudFilterOperator.greaterThanOrEqual: 'gte',
        CrudFilterOperator.lessThan: 'lt',
        CrudFilterOperator.lessThanOrEqual: 'lte',
        CrudFilterOperator.isIn: 'in',
        CrudFilterOperator.isNull: 'null',
        CrudFilterOperator.isNotNull: 'nnull',
      };

      // When
      await dataSource.getList(
        CrudListParams(
          filters: [
            for (final op in expected.keys)
              CrudFilter(field: 'f', operator: op, value: 1),
            const CrudFilter.and([]),
          ],
        ),
      );

      // Then
      final filters = jsonDecode(capturedQuery()['filters'] as String) as List;
      expect(filters.map((dynamic f) => (f as Map)['operator']).toList(), [
        ...expected.values,
        'and',
      ]);
    });

    test('마지막 페이지는 pageSize보다 적어도 정상으로 본다', () async {
      // Given
      stubList({
        'data': [
          {'id': '21', 'name': 'U'},
        ],
        'total': 21,
      });

      // When
      final page = await dataSource.getList(const CrudListParams(page: 3));

      // Then
      expect(page.items, hasLength(1));
      expect(page.total, 21);
    });

    test('서버가 요청한 pageSize를 따르지 않으면 StateError로 즉시 실패한다', () async {
      // Given: pageSize=20을 요청했지만 서버가 기본값 10개만 반환
      stubList({
        'data': [
          for (var i = 0; i < 10; i++) {'id': '$i', 'name': 'N$i'},
        ],
        'total': 25,
      });

      // When & Then
      expect(
        () => dataSource.getList(const CrudListParams(pageSize: 20)),
        throwsA(isA<StateError>()),
      );
    });

    test('응답에 total이 없으면 보고하고 ResponseContractError로 실패한다', () async {
      // Given
      stubList({'data': <dynamic>[]});

      // When & Then
      await expectLater(
        dataSource.getList(const CrudListParams()),
        throwsA(isA<ResponseContractError>()),
      );
      expect(reported.single, isA<ResponseContractError>());
    });

    test('본문이 객체가 아니면 ResponseContractError로 실패한다', () async {
      // Given
      when(
        () => mockHttp.get(any(), query: any(named: 'query')),
      ).thenAnswer((_) async => <dynamic>[]);

      // When & Then
      await expectLater(
        dataSource.getList(const CrudListParams()),
        throwsA(isA<ResponseContractError>()),
      );
    });
  });

  group('getOne', () {
    test('ID를 URL 인코딩한 경로로 조회하고 data를 DTO로 바꾼다', () async {
      // Given
      when(() => mockHttp.get(any())).thenAnswer(
        (_) async => {
          'data': {'id': 'a/b', 'name': 'A'},
        },
      );

      // When
      final dto = await dataSource.getOne('a/b');

      // Then
      expect(dto.id, 'a/b');
      verify(() => mockHttp.get('$resourcePath/a%2Fb')).called(1);
    });

    test('data가 없으면 보고하고 ResponseContractError로 실패한다', () async {
      // Given
      when(
        () => mockHttp.get(any()),
      ).thenAnswer((_) async => {'id': '1', 'name': 'A'});

      // When & Then
      await expectLater(
        dataSource.getOne('1'),
        throwsA(isA<ResponseContractError>()),
      );
      expect(reported, hasLength(1));
    });
  });

  group('getMany', () {
    test('단건 조회를 ids 순서대로 보내고 DTO 목록을 반환한다', () async {
      // Given
      when(() => mockHttp.get(any())).thenAnswer((invocation) async {
        final path = invocation.positionalArguments.first as String;
        final id = path.split('/').last;
        return {
          'data': {'id': id, 'name': 'N$id'},
        };
      });

      // When
      final dtos = await dataSource.getMany(['2', '1']);

      // Then
      expect(dtos.map((e) => e.id), ['2', '1']);
    });

    test('하나라도 실패하면 실패한다', () async {
      // Given
      when(() => mockHttp.get(any())).thenThrow(
        const HttpStatusException(statusCode: 404, code: 'RESOURCE_NOT_FOUND'),
      );

      // When & Then
      await expectLater(
        dataSource.getMany(['1', '2']),
        throwsA(isA<HttpStatusException>()),
      );
    });
  });

  group('create', () {
    test('POST로 body를 전송하고 data를 DTO로 바꾼다', () async {
      // Given
      when(() => mockHttp.post(any(), any())).thenAnswer(
        (_) async => {
          'data': {'id': '1', 'name': 'New'},
        },
      );

      // When
      final dto = await dataSource.create({'name': 'New'});

      // Then
      expect(dto.name, 'New');
      verify(() => mockHttp.post(resourcePath, {'name': 'New'})).called(1);
    });
  });

  group('update', () {
    test('PATCH로 body를 전송하고 data를 DTO로 바꾼다', () async {
      // Given
      when(() => mockHttp.patch(any(), any())).thenAnswer(
        (_) async => {
          'data': {'id': '1', 'name': 'Edited'},
        },
      );

      // When
      final dto = await dataSource.update('1', {'name': 'Edited'});

      // Then
      expect(dto.name, 'Edited');
      verify(
        () => mockHttp.patch('$resourcePath/1', {'name': 'Edited'}),
      ).called(1);
    });
  });

  group('delete', () {
    test('DELETE 응답을 CrudDeleteResult로 바꾼다', () async {
      // Given
      when(() => mockHttp.delete(any())).thenAnswer(
        (_) async => {
          'data': {
            'id': '1',
            'type': 'items',
            'metadata': {'deletedAt': '2026-12-10T00:00:00+00:00'},
          },
        },
      );

      // When
      final result = await dataSource.delete('1');

      // Then
      expect(result.id, '1');
      expect(result.type, 'items');
      expect(result.deletedAt, DateTime.utc(2026, 12, 10));
      verify(() => mockHttp.delete('$resourcePath/1')).called(1);
    });

    test('metadata가 없어도 deletedAt만 null로 성공한다', () async {
      // Given
      when(() => mockHttp.delete(any())).thenAnswer(
        (_) async => {
          'data': {'id': '1', 'type': 'items'},
        },
      );

      // When
      final result = await dataSource.delete('1');

      // Then
      expect(result.deletedAt, isNull);
    });

    test('204처럼 본문이 없으면 요청한 id로 결과를 만든다', () async {
      // Given
      when(() => mockHttp.delete(any())).thenAnswer((_) async => null);

      // When
      final result = await dataSource.delete('1');

      // Then
      expect(result.id, '1');
      expect(result.type, resourcePath.split('/').last);
      expect(result.deletedAt, isNull);
    });

    test('삭제 스텁이 아닌 엔티티 본문이어도 요청한 id로 결과를 만든다', () async {
      // Given
      when(() => mockHttp.delete(any())).thenAnswer(
        (_) async => {
          'data': {'id': '1', 'name': 'removed'},
        },
      );

      // When
      final result = await dataSource.delete('1');

      // Then
      expect(result.id, '1');
      expect(result.type, resourcePath.split('/').last);
    });

    test('HttpStatusException이 전파된다', () async {
      // Given
      when(
        () => mockHttp.delete(any()),
      ).thenThrow(const HttpStatusException(statusCode: 404));

      // When & Then
      await expectLater(
        dataSource.delete('1'),
        throwsA(isA<HttpStatusException>()),
      );
    });
  });
}
