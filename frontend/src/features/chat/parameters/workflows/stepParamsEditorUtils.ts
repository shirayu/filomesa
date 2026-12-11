export const safeParse = (json: string): unknown => {
  try {
    return JSON.parse(json.trim());
  } catch {
    return undefined;
  }
};

export const asOptionalObject = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

export const asObject = (value: unknown): Record<string, unknown> => asOptionalObject(value) ?? {};

export const serializePatch = (patch: Record<string, unknown>): string =>
  Object.keys(patch).length === 0 ? "" : JSON.stringify({ patch }, null, 2);
