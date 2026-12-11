export const OPERATION_TYPES = ["regex_extract", "regex_replace", "take_prefix"] as const;
export type OperationType = (typeof OPERATION_TYPES)[number];

export type TransformOperation = {
  type: OperationType;
  pattern?: string;
  flags?: string;
  group?: number;
  fallback?: string;
  replacement?: string;
  max_chars?: number;
};

export const DEFAULT_OPERATION: TransformOperation = {
  type: "regex_extract",
  pattern: "",
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const parseRegexReplaceOperation = (parsed: Record<string, unknown>): TransformOperation => ({
  type: "regex_replace",
  pattern: typeof parsed.pattern === "string" ? parsed.pattern : "",
  flags: typeof parsed.flags === "string" ? parsed.flags : undefined,
  replacement: typeof parsed.replacement === "string" ? parsed.replacement : "",
});

const parseTakePrefixOperation = (parsed: Record<string, unknown>): TransformOperation => ({
  type: "take_prefix",
  max_chars: typeof parsed.max_chars === "number" ? parsed.max_chars : 1,
});

const parseRegexExtractOperation = (parsed: Record<string, unknown>): TransformOperation => ({
  type: "regex_extract",
  pattern: typeof parsed.pattern === "string" ? parsed.pattern : "",
  flags: typeof parsed.flags === "string" ? parsed.flags : undefined,
  group: typeof parsed.group === "number" ? parsed.group : undefined,
  fallback: typeof parsed.fallback === "string" ? parsed.fallback : undefined,
});

export const parseOperation = (value: unknown): TransformOperation => {
  if (!isRecord(value)) return DEFAULT_OPERATION;
  if (value.type === "regex_replace") return parseRegexReplaceOperation(value);
  if (value.type === "take_prefix") return parseTakePrefixOperation(value);
  return parseRegexExtractOperation(value);
};

export const serializeOperation = (operation: TransformOperation): Record<string, unknown> => {
  if (operation.type === "take_prefix") {
    return {
      type: operation.type,
      max_chars: typeof operation.max_chars === "number" && operation.max_chars > 0 ? operation.max_chars : 1,
    };
  }
  if (operation.type === "regex_replace") {
    return {
      type: operation.type,
      pattern: operation.pattern ?? "",
      ...(operation.flags ? { flags: operation.flags } : {}),
      replacement: operation.replacement ?? "",
    };
  }
  return {
    type: operation.type,
    pattern: operation.pattern ?? "",
    ...(operation.flags ? { flags: operation.flags } : {}),
    ...(typeof operation.group === "number" ? { group: operation.group } : {}),
    ...(operation.fallback ? { fallback: operation.fallback } : {}),
  };
};

export const moveItem = <T>(items: readonly T[], from: number, to: number): T[] => {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
};

export const getDefaultOperationByType = (type: OperationType): TransformOperation => {
  if (type === "regex_replace") return { type, pattern: "", replacement: "" };
  if (type === "take_prefix") return { type, max_chars: 1 };
  return { type, pattern: "" };
};

export const createOperationKeys = (operations: readonly TransformOperation[]): string[] => {
  const seenCounts = new Map<string, number>();
  return operations.map((operation) => {
    const baseKey = JSON.stringify(serializeOperation(operation));
    const count = (seenCounts.get(baseKey) ?? 0) + 1;
    seenCounts.set(baseKey, count);
    return `${baseKey}:${count}`;
  });
};
