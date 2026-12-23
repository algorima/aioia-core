/**
 * An expected failure of an API request: an HTTP error response or no
 * response. Callers handle a RequestFailedError and rethrow anything else as a
 * bug (ADR-0004). A broken contract is a ResponseContractError, outside this
 * root.
 *
 * @example
 * try {
 *   await repository.getList();
 * } catch (error) {
 *   if (!(error instanceof RequestFailedError)) throw error;
 *   // show a fallback
 * }
 */
export class RequestFailedError extends Error {
  /**
   * The error this one wraps, if any. A class field rather than ErrorOptions
   * because the build targets ES2020.
   */
  readonly cause?: unknown;

  constructor(message: string, cause?: unknown) {
    super(message);
    this.name = "RequestFailedError";
    this.cause = cause;
    Object.setPrototypeOf(this, RequestFailedError.prototype);
  }
}

/**
 * No response arrived: the request was rejected, timed out
 * (AbortSignal.timeout) or the body stream failed.
 * A request the caller aborted is not wrapped.
 */
export class NetworkError extends RequestFailedError {
  constructor(message: string, cause?: unknown) {
    super(message, cause);
    this.name = "NetworkError";
    Object.setPrototypeOf(this, NetworkError.prototype);
  }
}

/**
 * Not a RequestFailedError. A response arrived but broke the contract: the
 * body could not be parsed, or it failed schema validation. This is a bug, not
 * an expected failure: the library reports it before throwing, and callers
 * rethrow it unless they choose to show a fallback (ADR-0004).
 */
export class ResponseContractError extends Error {
  /** The error this one wraps: the JSON or schema failure. */
  readonly cause?: unknown;

  constructor(message: string, cause?: unknown) {
    super(message);
    this.cause = cause;
    this.name = "ResponseContractError";
    Object.setPrototypeOf(this, ResponseContractError.prototype);
  }
}

/**
 * HTTP error response.
 * Follows RFC 9457 Problem Details for HTTP APIs pattern.
 *
 * @example
 * throw new HttpStatusError('Resource not found', 'RESOURCE_NOT_FOUND', 404);
 */
export class HttpStatusError extends RequestFailedError {
  /** HTTP status code */
  readonly statusCode: number;

  /**
   * Machine-readable error code the response carried, for client-side error
   * handling. Undefined when the response carried none, such as a gateway's
   * HTML page.
   */
  readonly code: string | undefined;

  constructor(message: string, code: string | undefined, statusCode: number) {
    super(message);
    this.name = "HttpStatusError";
    this.statusCode = statusCode;
    this.code = code;
    Object.setPrototypeOf(this, HttpStatusError.prototype);
  }

  /**
   * Check if this error matches a specific error code. False when the
   * response carried no code.
   */
  hasCode(code: string): boolean {
    return this.code === code;
  }

  /**
   * Convert to a plain object for serialization. `code` is left out when the
   * response carried none.
   */
  toJSON(): { status: number; detail: string; code?: string } {
    return {
      status: this.statusCode,
      detail: this.message,
      ...(this.code === undefined ? {} : { code: this.code }),
    };
  }
}

/**
 * Server error (5xx status codes).
 * Use for unexpected server errors, database failures, or external service issues.
 *
 * @example
 * throw new HttpServerError('Database connection failed', 'DATABASE_ERROR');
 */
export class HttpServerError extends HttpStatusError {
  constructor(message: string, code: string | undefined, statusCode = 500) {
    super(message, code, statusCode);
    this.name = "HttpServerError";
    Object.setPrototypeOf(this, HttpServerError.prototype);
  }
}

/**
 * Client error (4xx status codes).
 * Use for validation errors, authentication failures, or resource not found.
 *
 * @example
 * throw new HttpClientError('Invalid email format', 'VALIDATION_ERROR', 422);
 */
export class HttpClientError extends HttpStatusError {
  constructor(message: string, code: string | undefined, statusCode = 400) {
    super(message, code, statusCode);
    this.name = "HttpClientError";
    Object.setPrototypeOf(this, HttpClientError.prototype);
  }
}
