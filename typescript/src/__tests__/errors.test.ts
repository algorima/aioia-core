import {
  HttpStatusError,
  RequestFailedError,
  HttpServerError,
  HttpClientError,
  ResponseContractError,
  NetworkError,
  ERROR_CODES,
} from "../errors";

describe("RequestFailedError hierarchy", () => {
  it("should put HTTP error responses under RequestFailedError", () => {
    expect(new HttpStatusError("Test", "TEST_CODE", 400)).toBeInstanceOf(
      RequestFailedError,
    );
    expect(new HttpClientError("Test", "TEST_CODE")).toBeInstanceOf(
      RequestFailedError,
    );
    expect(new HttpServerError("Test", "TEST_CODE")).toBeInstanceOf(
      RequestFailedError,
    );
  });

  it("should put NetworkError under RequestFailedError but not HttpStatusError", () => {
    const network = new NetworkError("Network request failed");

    expect(network).toBeInstanceOf(RequestFailedError);
    expect(network).not.toBeInstanceOf(HttpStatusError);
  });

  it("should keep ResponseContractError, a bug, out of RequestFailedError", () => {
    const original = new SyntaxError("Unexpected token <");
    const invalid = new ResponseContractError(
      "Response body is not JSON",
      original,
    );

    expect(invalid).toBeInstanceOf(Error);
    expect(invalid).not.toBeInstanceOf(RequestFailedError);
    expect(invalid.cause).toBe(original);
  });

  it("should keep the original error as cause", () => {
    const original = new TypeError("fetch failed");
    const error = new NetworkError("Network request failed", original);

    expect(error.cause).toBe(original);
    expect(error.name).toBe("NetworkError");
    expect(error).toBeInstanceOf(Error);
  });

  it("should name ResponseContractError", () => {
    const error = new ResponseContractError("bad body");

    expect(error.name).toBe("ResponseContractError");
    expect(error.cause).toBeUndefined();
  });
});

describe("HttpStatusError", () => {
  it("should create error with correct properties", () => {
    const error = new HttpStatusError(
      "Resource not found",
      "RESOURCE_NOT_FOUND",
      404,
    );

    expect(error.message).toBe("Resource not found");
    expect(error.code).toBe("RESOURCE_NOT_FOUND");
    expect(error.statusCode).toBe(404);
    expect(error.name).toBe("HttpStatusError");
  });

  it("should be instanceof Error", () => {
    const error = new HttpStatusError("Test", "TEST_CODE", 400);

    expect(error).toBeInstanceOf(Error);
    expect(error).toBeInstanceOf(HttpStatusError);
  });

  describe("hasCode", () => {
    it("should return true for matching code", () => {
      const error = new HttpStatusError("Test", ERROR_CODES.UNAUTHORIZED, 401);

      expect(error.hasCode(ERROR_CODES.UNAUTHORIZED)).toBe(true);
    });

    it("should return false for non-matching code", () => {
      const error = new HttpStatusError("Test", ERROR_CODES.UNAUTHORIZED, 401);

      expect(error.hasCode(ERROR_CODES.FORBIDDEN)).toBe(false);
    });

    it("should return false when the response carried no code", () => {
      const error = new HttpStatusError(
        "413 Payload Too Large",
        undefined,
        413,
      );

      expect(error.code).toBeUndefined();
      expect(error.hasCode(ERROR_CODES.INTERNAL_SERVER_ERROR)).toBe(false);
    });
  });

  it("should leave code out of toJSON when the response carried none", () => {
    const error = new HttpStatusError("502 Bad Gateway", undefined, 502);

    expect(JSON.parse(JSON.stringify(error))).toEqual({
      status: 502,
      detail: "502 Bad Gateway",
    });
  });

  describe("toJSON", () => {
    it("should serialize to RFC 9457 format", () => {
      const error = new HttpStatusError(
        "Invalid input",
        "VALIDATION_ERROR",
        422,
      );

      expect(error.toJSON()).toEqual({
        status: 422,
        detail: "Invalid input",
        code: "VALIDATION_ERROR",
      });
    });
  });
});

describe("HttpServerError", () => {
  it("should default to status 500", () => {
    const error = new HttpServerError("Database failed", "DATABASE_ERROR");

    expect(error.statusCode).toBe(500);
    expect(error.name).toBe("HttpServerError");
  });

  it("should allow custom status code", () => {
    const error = new HttpServerError(
      "Service unavailable",
      "EXTERNAL_SERVICE_ERROR",
      503,
    );

    expect(error.statusCode).toBe(503);
  });

  it("should be instanceof HttpStatusError", () => {
    const error = new HttpServerError("Test", "TEST_CODE");

    expect(error).toBeInstanceOf(HttpStatusError);
    expect(error).toBeInstanceOf(HttpServerError);
  });

  it("should serialize to JSON correctly", () => {
    const error = new HttpServerError("Database failed", "DATABASE_ERROR", 503);

    expect(error.toJSON()).toEqual({
      status: 503,
      detail: "Database failed",
      code: "DATABASE_ERROR",
    });
  });
});

describe("HttpClientError", () => {
  it("should default to status 400", () => {
    const error = new HttpClientError("Bad request", "VALIDATION_ERROR");

    expect(error.statusCode).toBe(400);
    expect(error.name).toBe("HttpClientError");
  });

  it("should allow custom status code", () => {
    const error = new HttpClientError("Not found", "RESOURCE_NOT_FOUND", 404);

    expect(error.statusCode).toBe(404);
  });

  it("should be instanceof HttpStatusError", () => {
    const error = new HttpClientError("Test", "TEST_CODE");

    expect(error).toBeInstanceOf(HttpStatusError);
    expect(error).toBeInstanceOf(HttpClientError);
  });

  it("should serialize to JSON correctly", () => {
    const error = new HttpClientError("Invalid input", "VALIDATION_ERROR", 422);

    expect(error.toJSON()).toEqual({
      status: 422,
      detail: "Invalid input",
      code: "VALIDATION_ERROR",
    });
  });
});
