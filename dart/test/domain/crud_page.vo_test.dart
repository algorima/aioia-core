import 'package:aioia_core/src/domain/crud_filter.vo.dart';
import 'package:aioia_core/src/domain/crud_filter_operator.enum.dart';
import 'package:aioia_core/src/domain/crud_list_params.vo.dart';
import 'package:aioia_core/src/domain/crud_page.vo.dart';
import 'package:test/test.dart';

void main() {
  group('CrudPage', () {
    test('map은 아이템만 변환하고 메타데이터를 유지한다', () {
      const page = CrudPage<int>(
        items: [1, 2],
        total: 30,
        page: 3,
        pageSize: 2,
      );

      final mapped = page.map((e) => 'item$e');

      expect(mapped.items, ['item1', 'item2']);
      expect(mapped.total, 30);
      expect(mapped.page, 3);
      expect(mapped.pageSize, 2);
    });
  });

  group('CrudListParams', () {
    test('copyWith는 지정한 값만 바꾼다', () {
      const filter = CrudFilter(
        field: 'status',
        operator: CrudFilterOperator.equals,
        value: 'ACTIVE',
      );
      const params = CrudListParams(pageSize: 20, filters: [filter]);

      final next = params.copyWith(page: 2);

      expect(next.page, 2);
      expect(next.pageSize, 20);
      expect(next.filters, [filter]);
    });

    test('범위를 벗어난 pageSize는 assert로 막는다', () {
      expect(
        () => CrudListParams(pageSize: 101),
        throwsA(isA<AssertionError>()),
      );
    });
  });

  group('CrudFilter', () {
    test('조건 묶음은 field가 없고 isConditional이 true다', () {
      const filter = CrudFilter.or([]);
      expect(filter.isConditional, isTrue);
      expect(filter.operator, CrudFilterOperator.or);
    });

    test('isNull/isNotNull이 아닌데 value가 null이면 assert로 막는다', () {
      expect(
        () => CrudFilter(field: 'f', operator: CrudFilterOperator.equals),
        throwsA(isA<AssertionError>()),
      );
    });

    test('isNull/isNotNull은 value 없이 만들 수 있다', () {
      expect(
        () => const CrudFilter(field: 'f', operator: CrudFilterOperator.isNull),
        returnsNormally,
      );
    });

    test('단일 필드 생성자에 or/and 연산자를 쓰면 assert로 막는다', () {
      expect(
        () => CrudFilter(field: 'f', operator: CrudFilterOperator.and),
        throwsA(isA<AssertionError>()),
      );
    });
  });
}
