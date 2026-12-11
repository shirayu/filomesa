const SENSITIVE_KEY_SUBSTRINGS = ["token", "password", "secret", "key", "authorization", "cookie"];
const isSensitiveKey = (key: string): boolean => {
  const lowerKey = key.toLowerCase();
  return SENSITIVE_KEY_SUBSTRINGS.some((substring) => lowerKey.includes(substring));
};
const MAX_CLIENT_CONTEXT_KEYS = 20;
const MAX_CLIENT_CONTEXT_STRING_LENGTH = 200;

const truncateString = (value: string): string => {
  if (value.length <= MAX_CLIENT_CONTEXT_STRING_LENGTH) {
    return value;
  }
  return `${value.slice(0, MAX_CLIENT_CONTEXT_STRING_LENGTH)}... [truncated]`;
};

const sanitizeClientContextValue = (value: unknown): unknown => {
  if (typeof value === "string") {
    return truncateString(value);
  }
  if (typeof value === "number" || typeof value === "boolean" || value === null) {
    return value;
  }
  if (value instanceof Error) {
    return {
      name: value.name,
      message: truncateString(value.message),
    };
  }
  if (Array.isArray(value)) {
    return value.slice(0, MAX_CLIENT_CONTEXT_KEYS).map(sanitizeClientContextValue);
  }
  if (typeof value === "object" && value) {
    const result: Record<string, unknown> = {};
    for (const [key, nestedValue] of Object.entries(value).slice(0, MAX_CLIENT_CONTEXT_KEYS)) {
      result[key] = isSensitiveKey(key) ? "[redacted]" : sanitizeClientContextValue(nestedValue);
    }
    return result;
  }
  return String(value);
};

/**
 * Backend-sourced OperationError.context is already redacted server-side
 * (see docs/backend/architecture/error_handling.md Client Payload Contract).
 * Frontend/client-generated context has no such guarantee, so mask any value
 * whose key looks sensitive before it reaches notification history.
 */
export const redactClientContext = (
  context: Readonly<Record<string, unknown>> | null | undefined,
): Record<string, unknown> | null | undefined => {
  if (!context) {
    return context;
  }

  const result: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(context).slice(0, MAX_CLIENT_CONTEXT_KEYS)) {
    result[key] = isSensitiveKey(key) ? "[redacted]" : sanitizeClientContextValue(value);
  }
  return result;
};
