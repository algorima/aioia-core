import 'package:aioia_core/src/errors/request_failed.exception.dart';
import 'package:aioia_core/src/errors/response_contract.error.dart';
import 'package:test/test.dart';

void main() {
  group('HttpStatusException.fromResponse', () {
    test('구조화된 detail에서 code와 message를 읽는다', () {
      final e = HttpStatusException.fromResponse(400, {
        'detail': {'detail': '잘못된 요청', 'code': 'INVALID_REQUEST'},
      });

      expect(e.statusCode, 400);
      expect(e.code, 'INVALID_REQUEST');
      expect(e.message, '잘못된 요청');
    });

    test('최상위 detail과 code도 읽는다', () {
      final e = HttpStatusException.fromResponse(409, {
        'detail': '이미 충전했습니다',
        'code': 'RECHARGE_CONFLICT',
      });

      expect(e.code, 'RECHARGE_CONFLICT');
      expect(e.message, '이미 충전했습니다');
    });

    test('detail이 문자열이면 message로만 쓴다', () {
      final e = HttpStatusException.fromResponse(422, {'detail': 'bad'});

      expect(e.code, isNull);
      expect(e.message, 'bad');
    });

    test('code가 문자열이 아니면 code만 비운다', () {
      final e = HttpStatusException.fromResponse(500, {
        'detail': {'detail': 'oops', 'code': 1},
      });

      expect(e.code, isNull);
      expect(e.message, 'oops');
    });

    test('빈 문자열은 없는 값으로 본다', () {
      final e = HttpStatusException.fromResponse(500, {
        'detail': {'detail': '', 'code': ''},
      });

      expect(e.code, isNull);
      expect(e.message, isNull);
    });

    test('본문이 객체가 아니면 code와 message를 비운다', () {
      final e = HttpStatusException.fromResponse(502, 'text');

      expect(e.statusCode, 502);
      expect(e.code, isNull);
      expect(e.message, isNull);
    });
  });

  group('HttpStatusException 상태 범위', () {
    test('400–499만 isClientError다', () {
      expect(const HttpStatusException(statusCode: 400).isClientError, isTrue);
      expect(const HttpStatusException(statusCode: 499).isClientError, isTrue);
      expect(const HttpStatusException(statusCode: 399).isClientError, isFalse);
      expect(const HttpStatusException(statusCode: 500).isClientError, isFalse);
    });

    test('500–599만 isServerError다', () {
      expect(const HttpStatusException(statusCode: 500).isServerError, isTrue);
      expect(const HttpStatusException(statusCode: 599).isServerError, isTrue);
      expect(const HttpStatusException(statusCode: 499).isServerError, isFalse);
      expect(const HttpStatusException(statusCode: 600).isServerError, isFalse);
    });

    test('3xx는 4xx도 5xx도 아니다', () {
      const e = HttpStatusException(statusCode: 307);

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
