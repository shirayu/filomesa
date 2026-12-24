import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import {
  CHAT_ERROR_CODE,
  EXTERNAL_API_ERROR_CODE,
  STREAM_FAILURE_PHASE,
  STREAMING_ERROR_CONTEXT_PAIRED_KEYS,
  STREAMING_ERROR_CONTEXT_VALUE_KINDS,
  STREAMING_ERROR_DETAIL_MAX_LENGTH,
  VALIDATION_ERROR_CODE,
} from "@/types/api/contracts.gen";
import type { OperationError } from "@/types/errors";

export type OperationErrorNormalizer = (
  error: unknown,
  defaultMessage: string,
  t: (key: string) => string,
) => OperationError;

const getErrorName = (error: unknown): string | null => {
  if (error instanceof Error) {
    return error.name;
  }
  if (typeof error === "object" && error !== null && "name" in error) {
    return typeof error.name === "string" ? error.name : null;
  }
  return null;
};

const isTransportError = (error: unknown, normalized: OperationError): boolean => {
  if (normalized.source !== "client") {
    return false;
  }

  const errorName = getErrorName(error);
  if (errorName === "NetworkError" || errorName === "TimeoutError") {
    return true;
  }

  return (
    error instanceof TypeError && (error.message.toLowerCase().includes("fetch") || error.message === "Load failed")
  );
};

const PROVIDER_DIAGNOSTIC_CODES = new Set<string>([
  CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
  CHAT_ERROR_CODE.INFERENCE_PAUSED,
  CHAT_ERROR_CODE.MODEL_UNAVAILABLE,
  EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
  EXTERNAL_API_ERROR_CODE.OPENAI_RATE_LIMIT,
  EXTERNAL_API_ERROR_CODE.OPENAI_STREAM_INTERRUPTED,
  EXTERNAL_API_ERROR_CODE.OPENAI_TIMEOUT,
  VALIDATION_ERROR_CODE.FIELD_INVALID,
]);

type StreamContextValueKind =
  (typeof STREAMING_ERROR_CONTEXT_VALUE_KINDS)[keyof typeof STREAMING_ERROR_CONTEXT_VALUE_KINDS];

const isStreamContextKey = (key: string): key is keyof typeof STREAMING_ERROR_CONTEXT_VALUE_KINDS =>
  Object.hasOwn(STREAMING_ERROR_CONTEXT_VALUE_KINDS, key);

const isValidStreamContextValue = (kind: StreamContextValueKind, value: unknown): boolean => {
  switch (kind) {
    case "string":
      return typeof value === "string";
    case "integer":
      return typeof value === "number" && Number.isInteger(value);
    case "positive_integer":
      return typeof value === "number" && Number.isInteger(value) && value > 0;
    case "number":
      return typeof value === "number" && Number.isFinite(value);
    case "string_or_integer":
      return typeof value === "string" || (typeof value === "number" && Number.isInteger(value));
  }
};

const projectStreamDetail = (detail: string | null | undefined): string | undefined => {
  if (detail == null) return undefined;
  let normalized = "";
  let pendingSpace = false;
  for (const character of detail) {
    const codePoint = character.codePointAt(0) ?? 0;
    const isControl = codePoint <= 0x1f || (codePoint >= 0x7f && codePoint <= 0x9f);
    if (character.trim() === "" || isControl) {
      pendingSpace = normalized.length > 0;
      continue;
    }
    if (pendingSpace) normalized += " ";
    normalized += character;
    pendingSpace = false;
  }
  if (!normalized) return undefined;
  const characters = Array.from(normalized);
  return characters.length > STREAMING_ERROR_DETAIL_MAX_LENGTH
    ? `${characters.slice(0, STREAMING_ERROR_DETAIL_MAX_LENGTH - 1).join("")}…`
    : normalized;
};

const projectStreamContext = (
  context: Record<string, unknown> | null | undefined,
  errorCode: StreamingError["response"]["error_code"],
): Record<string, unknown> | undefined => {
  if (!context) return undefined;
  const projected = Object.fromEntries(
    Object.entries(context).filter(
      ([key, value]) =>
        isStreamContextKey(key) && isValidStreamContextValue(STREAMING_ERROR_CONTEXT_VALUE_KINDS[key], value),
    ),
  );
  if (
    errorCode !== CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED ||
    !STREAMING_ERROR_CONTEXT_PAIRED_KEYS.every((key) => key in projected)
  ) {
    for (const key of STREAMING_ERROR_CONTEXT_PAIRED_KEYS) delete projected[key];
  }
  return Object.keys(projected).length > 0 ? projected : undefined;
};

export const toStreamOperationError = (
  error: unknown,
  t: (key: string) => string,
  normalizeError: OperationErrorNormalizer,
): OperationError => {
  const normalized = normalizeError(error, "Chat request failed", t);
  if (isTransportError(error, normalized)) {
    return { ...normalized, source: "stream" as const };
  }
  if (error instanceof StreamingError) {
    const providerDiagnostic = PROVIDER_DIAGNOSTIC_CODES.has(error.response.error_code);
    const providerLoadEnded =
      error.response.error_code === EXTERNAL_API_ERROR_CODE.OPENAI_STREAM_INTERRUPTED &&
      error.response.context?.phase === STREAM_FAILURE_PHASE.PROVIDER_LOAD_EOF;
    return {
      ...normalized,
      detail: providerLoadEnded
        ? t("error.externalApi.openaiStreamInterruptedAfterLoad")
        : providerDiagnostic
          ? projectStreamDetail(error.response.detail)
          : undefined,
      context: providerDiagnostic ? projectStreamContext(error.response.context, error.response.error_code) : undefined,
      debug: undefined,
    };
  }
  return normalized;
};
