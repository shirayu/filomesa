import { describe, expect, it } from "vitest";
import {
  AUTH_ERROR_CODE,
  CHAT_ERROR_CODE,
  DATABASE_ERROR_CODE,
  type ErrorCode,
  EXTERNAL_API_ERROR_CODE,
  MEDIA_ERROR_CODE,
  PROVIDER_ERROR_CODE,
  SERVER_ERROR_CODE,
  VALIDATION_ERROR_CODE,
} from "@/types/api/contracts.gen";
import { ATTACHMENT_UPLOAD_CLASSIFIED_API_ERROR_CODES, normalizeAttachmentUploadError } from "../uploadError";

const GENERATED_ERROR_CODES: readonly ErrorCode[] = [
  ...Object.values(AUTH_ERROR_CODE),
  ...Object.values(CHAT_ERROR_CODE),
  ...Object.values(DATABASE_ERROR_CODE),
  ...Object.values(EXTERNAL_API_ERROR_CODE),
  ...Object.values(MEDIA_ERROR_CODE),
  ...Object.values(PROVIDER_ERROR_CODE),
  ...Object.values(SERVER_ERROR_CODE),
  ...Object.values(VALIDATION_ERROR_CODE),
];

describe("normalizeAttachmentUploadError", () => {
  it("classifies retryable API upload failures by generated ErrorCode", () => {
    expect(
      normalizeAttachmentUploadError({
        detail: "storage down",
        error_code: MEDIA_ERROR_CODE.STORAGE_ERROR,
        category: "media",
        status: 500,
      }),
    ).toMatchObject({
      failureKind: "api",
      errorCode: MEDIA_ERROR_CODE.STORAGE_ERROR,
      retryable: true,
    });

    expect(
      normalizeAttachmentUploadError({
        detail: "busy",
        error_code: MEDIA_ERROR_CODE.MEDIA_TRANSFORM_BUSY,
        category: "media",
        status: 429,
      }),
    ).toMatchObject({
      failureKind: "api",
      errorCode: MEDIA_ERROR_CODE.MEDIA_TRANSFORM_BUSY,
      retryable: true,
    });

    expect(
      normalizeAttachmentUploadError({
        detail: "internal",
        error_code: SERVER_ERROR_CODE.INTERNAL_ERROR,
        category: "server",
      }),
    ).toMatchObject({
      failureKind: "api",
      errorCode: SERVER_ERROR_CODE.INTERNAL_ERROR,
      retryable: true,
    });
  });

  it("classifies non-retryable API upload failures by generated ErrorCode", () => {
    for (const errorCode of [
      MEDIA_ERROR_CODE.FILE_TOO_LARGE,
      MEDIA_ERROR_CODE.UNSUPPORTED_MIME_TYPE,
      AUTH_ERROR_CODE.TOKEN_EXPIRED,
      SERVER_ERROR_CODE.MODEL_LEASE_CONTROL_REVISION_CONFLICT,
    ]) {
      expect(
        normalizeAttachmentUploadError({
          detail: "do not retry",
          error_code: errorCode,
          category: "media",
        }),
      ).toMatchObject({
        failureKind: "api",
        errorCode,
        retryable: false,
      });
    }
  });

  it("keeps response-less failures frontend-owned instead of inventing ErrorCode values", () => {
    expect(normalizeAttachmentUploadError(new TypeError("Failed to fetch"))).toMatchObject({
      failureKind: "network",
      errorCode: null,
      retryable: true,
    });

    expect(normalizeAttachmentUploadError(new Error("file construction failed"))).toMatchObject({
      failureKind: "client",
      errorCode: null,
      retryable: false,
    });

    expect(normalizeAttachmentUploadError(new DOMException("Upload aborted", "AbortError"))).toMatchObject({
      failureKind: "aborted",
      errorCode: null,
      retryable: false,
    });
  });

  it("classifies every generated API ErrorCode separately from response-less client failures", () => {
    expect([...ATTACHMENT_UPLOAD_CLASSIFIED_API_ERROR_CODES].sort()).toEqual([...GENERATED_ERROR_CODES].sort());
  });
});
