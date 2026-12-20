import 'dart:io';

import 'package:aioia_core/aioia_core.dart';
import 'package:test/test.dart';

void main() {
  test('Python·TypeScript 오류 코드 목록과 같다', () {
    final root = Directory.current.parent.path;
    final ts = File('$root/typescript/src/errors/codes.ts').readAsStringSync();
    final py = File(
      '$root/python/aioia_core/errors/error_codes.py',
    ).readAsStringSync();
    final tsCodes = RegExp(
      r'export const [A-Z_]+ = "([A-Z_]+)"',
    ).allMatches(ts).map((m) => m.group(1)!).toSet();
    final pyCodes = RegExp(
      r'^[A-Z_]+ = "([A-Z_]+)"',
      multiLine: true,
    ).allMatches(py).map((m) => m.group(1)!).toSet();

    expect(ErrorCodes.all, hasLength(16));
    expect(ErrorCodes.all.toSet(), tsCodes);
    expect(ErrorCodes.all.toSet(), pyCodes);
  });
}
