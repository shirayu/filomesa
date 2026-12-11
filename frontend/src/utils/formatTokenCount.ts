const TOKEN_COUNT_BASE = 1000;
const TOKEN_COUNT_UNITS = ["", "K", "M", "B"];

export interface CompactValueParts {
  value: string;
  unit: string;
}

/** Compact TokenCount -> human-readable value/unit parts for space-constrained, column-aligned badges (e.g. "128" + "K"). */
export function formatTokenCountCompactParts(tokens: number): CompactValueParts {
  if (tokens < TOKEN_COUNT_BASE) return { value: `${tokens}`, unit: "" };
  const i = Math.min(Math.floor(Math.log(tokens) / Math.log(TOKEN_COUNT_BASE)), TOKEN_COUNT_UNITS.length - 1);
  const value = tokens / TOKEN_COUNT_BASE ** i;
  const rounded = value >= 100 ? Math.round(value) : Number.parseFloat(value.toFixed(1));
  return { value: `${rounded}`, unit: TOKEN_COUNT_UNITS[i] };
}
