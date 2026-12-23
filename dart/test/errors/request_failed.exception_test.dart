import 'package:aioia_core/src/errors/request_failed.exception.dart';
import 'package:aioia_core/src/errors/response_contract.error.dart';
import 'package:test/test.dart';

void main() {
  group('HttpStatusException.fromResponse', () {
    test('구조화된 detail에서 code와 detail을 읽는다', () {
      final e = HttpStatusException.fromResponse(400, {
        'detail': {'detail': '잘못된 요청', 'code': 'INVALID_REQUEST'},
      });

      expect(e.status, 400);
      expect(e.code, 'INVALID_REQUEST');
      expect(e.detail, '잘못된 요청');
    });

    test('최상위 detail과 code도 읽는다', () {
      final e = HttpStatusException.fromResponse(409, {
        'detail': '이미 충전했습니다',
        'code': 'RECHARGE_CONFLICT',
      });

      expect(e.code, 'RECHARGE_CONFLICT');
      expect(e.detail, '이미 충전했습니다');
    });

    test('detail이 문자열이면 메시지로만 쓴다', () {
      final e = HttpStatusException.fromResponse(422, {'detail': 'bad'});

      expect(e.code, isNull);
      expect(e.detail, 'bad');
    });

    test('code가 문자열이 아니면 code만 비운다', () {
      final e = HttpStatusException.fromResponse(500, {
        'detail': {'detail': 'oops', 'code': 1},
      });

      expect(e.code, isNull);
      expect(e.detail, 'oops');
    });

    test('본문이 객체가 아니면 code와 detail을 비운다', () {
      final e = HttpStatusException.fromResponse(502, 'text');

      expect(e.status, 502);
      expect(e.code, isNull);
      expect(e.detail, isNull);
    });
  });

  group('HttpStatusException 상태 범위', () {
    test('400–499만 isClientError다', () {
      expect(const HttpStatusException(status: 400).isClientError, isTrue);
      expect(const HttpStatusException(status: 499).isClientError, isTrue);
      expect(const HttpStatusException(status: 399).isClientError, isFalse);
      expect(const HttpStatusException(status: 500).isClientError, isFalse);
    });

    test('500–599만 isServerError다', () {
      expect(const HttpStatusException(status: 500).isServerError, isTrue);
      expect(const HttpStatusException(status: 599).isServerError, isTrue);
      expect(const HttpStatusException(status: 499).isServerError, isFalse);
      expect(const HttpStatusException(status: 600).isServerError, isFalse);
    });

    test('3xx는 4xx도 5xx도 아니다', () {
      const e = HttpStatusException(status: 307);

      expect(e.isClientError, isFalse);
      expect(e.isServerError, isFalse);
    });
  });

  test('ResponseContractError는 예상된 요청 실패가 아니다', () {
    final Object error = ResponseContractError('bad envelope');

    expect(error, isA<Error>());
    expect(error, isNot(isA<RequestFailedException>()));
  });
}
