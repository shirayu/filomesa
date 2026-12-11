import { describe, expect, it } from "vitest";

import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import { BackendResponseError, parseErrorCode } from "./errors";

describe("error code parsing", () => {
  it("rejects category values as error codes", () => {
    expect(parseErrorCode("externalApi")).toBeNull();
  });

  it("accepts concrete error code values", () => {
    expect(parseErrorCode(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR)).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
  });
});

describe("BackendResponseError", () => {
  it("rejects an incomplete response before retaining it", () => {
    expect(
      () =>
        new BackendResponseError({
          detail: "missing occurrence identity",
          error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
          category: "externalApi",
        }),
    ).toThrow(TypeError);
  });
});
