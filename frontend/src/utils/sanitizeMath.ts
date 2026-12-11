/**
 * Closes unclosed math delimiters in markdown content.
 *
 * During streaming, an LLM may produce an opening `$$` or `$` without the
 * corresponding closing delimiter yet. remark-math would then treat the entire
 * remainder of the document as math, breaking the layout.
 * This function appends the missing delimiter so the renderer stays stable.
 */
const countOccurrences = (content: string, needle: string): number => content.split(needle).length - 1;

export function sanitizeMathDelimiters(content: string): string {
  // Handle unclosed block math ($$...$$)
  const blockMatches = countOccurrences(content, "$$");
  if (blockMatches % 2 !== 0) {
    return `${content}$$`;
  }

  // Handle unclosed inline math ($...$)
  // Temporarily remove $$ pairs so their $ characters don't skew the count.
  const withoutBlock = content.replaceAll("$$", "\x00\x00");
  const inlineMatches = countOccurrences(withoutBlock, "$");
  if (inlineMatches % 2 !== 0) {
    return `${content}$`;
  }

  return content;
}
