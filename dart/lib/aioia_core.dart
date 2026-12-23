/// AIoIA REST 규격을 따르는 서버용 generic CRUD 계층.
///
/// HTTP 클라이언트는 `CrudHttpClient` 포트 뒤에 두므로 이 패키지는 Flutter와
/// 특정 HTTP 라이브러리에 의존하지 않는다.
library;

export 'src/data/crud.remote_data_source.dart';
export 'src/data/crud.repository.dart';
export 'src/data/crud_api.remote_data_source.dart';
export 'src/domain/crud.entity.dart';
export 'src/domain/crud.repository.dart';
export 'src/domain/crud_delete_result.vo.dart';
export 'src/domain/crud_filter.vo.dart';
export 'src/domain/crud_filter_operator.enum.dart';
export 'src/domain/crud_list_params.vo.dart';
export 'src/domain/crud_page.vo.dart';
export 'src/domain/crud_sort.vo.dart';
export 'src/domain/crud_sort_order.enum.dart';
export 'src/errors/error_codes.dart';
export 'src/errors/request_failed.exception.dart';
export 'src/errors/response_contract.error.dart';
export 'src/http/crud_http_client.dart';
