import 'package:aioia_core/src/errors/api_request.exception.dart';
import 'package:test/test.dart';

void main() {
  group('ApiException.fromResponse', () {
    test('구조화된 detail에서 code와 detail을 읽는다', () {
      final e = ApiException.fromResponse(400, {
        'detail': {'detail': '잘못된 요청', 'code': 'INVALID_REQUEST'},
      });

      expect(e.status, 400);
      expect(e.code, 'INVALID_REQUEST');
      expect(e.detail, '잘못된 요청');
    });

    test('최상위 detail과 code도 읽는다', () {
      final e = ApiException.fromResponse(409, {
        'detail': '이미 충전했습니다',
        'code': 'RECHARGE_CONFLICT',
      });

      expect(e.code, 'RECHARGE_CONFLICT');
      expect(e.detail, '이미 충전했습니다');
    });

    test('detail이 문자열이면 메시지로만 쓴다', () {
      final e = ApiException.fromResponse(422, {'detail': 'bad'});

      expect(e.code, isNull);
      expect(e.detail, 'bad');
    });

    test('code가 문자열이 아니면 code만 비운다', () {
      final e = ApiException.fromResponse(500, {
        'detail': {'detail': 'oops', 'code': 1},
      });

      expect(e.code, isNull);
      expect(e.detail, 'oops');
    });

    test('본문이 객체가 아니거나 상태 코드가 없어도 만들어진다', () {
      final e = ApiException.fromResponse(null, 'text');

      expect(e.status, 0);
      expect(e.code, isNull);
      expect(e.detail, isNull);
    });
  });
}
