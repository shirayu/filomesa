const isWhitespaceChar = (char: string): boolean => char.trim().length === 0;

/** Splits on runs of whitespace, equivalent to `value.split(/\s+/)` without a regex. */
export const splitOnWhitespace = (value: string): string[] => {
  const tokens: string[] = [];
  let current = "";
  for (const char of value) {
    if (isWhitespaceChar(char)) {
      if (current.length > 0) {
        tokens.push(current);
        current = "";
      }
    } else {
      current += char;
    }
  }
  if (current.length > 0) tokens.push(current);
  return tokens;
};

/** Collapses runs of whitespace to a single space and trims, equivalent to
 * `value.replace(/\s+/g, " ").trim()` without a regex. */
export const collapseWhitespace = (value: string): string => splitOnWhitespace(value).join(" ");
