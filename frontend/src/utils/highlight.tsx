import type React from "react";
import { splitOnWhitespace } from "@/utils/whitespace";

/**
 * Highlight utility functions for search result rendering.
 */

/**
 * Color palette for highlighting search terms.
 * Each term in a multi-term search gets a different color.
 */
export const HIGHLIGHT_COLORS = [
  "bg-yellow-200 dark:bg-yellow-800",
  "bg-blue-200 dark:bg-blue-800",
  "bg-green-200 dark:bg-green-800",
  "bg-pink-200 dark:bg-pink-800",
  "bg-purple-200 dark:bg-purple-800",
  "bg-orange-200 dark:bg-orange-800",
  "bg-cyan-200 dark:bg-cyan-800",
  "bg-red-200 dark:bg-red-800",
] as const;

/**
 * Get a highlight color class for a specific term index.
 *
 * @param termIndex - The index of the search term (0-based)
 * @returns Tailwind CSS classes for background color (light and dark mode)
 *
 * @example
 * ```ts
 * const color1 = getHighlightColor(0); // "bg-yellow-200 dark:bg-yellow-800"
 * const color2 = getHighlightColor(1); // "bg-blue-200 dark:bg-blue-800"
 * const color9 = getHighlightColor(8); // Wraps around to first color
 * ```
 */
export function getHighlightColor(termIndex: number): string {
  return HIGHLIGHT_COLORS[termIndex % HIGHLIGHT_COLORS.length];
}

/**
 * Highlight matching terms in text with colored marks.
 *
 * @param text - The text to highlight
 * @param searchQuery - The search query containing terms to highlight
 * @returns React nodes with highlighted matches
 *
 * @example
 * ```tsx
 * highlightText("Hello world", "hello"); // <><mark>Hello</mark><span> world</span></>
 * highlightText("TypeScript React", "type react"); // Highlights both "Type" and "React"
 * ```
 */
/**
 * Extract a snippet of text around the first match of a search query, truncating with
 * ellipses when the match is not at the start/end of the text.
 *
 * @param text - The source text to extract a snippet from
 * @param searchQuery - The search query to locate within the text
 * @param radius - Number of characters to keep on each side of the match
 * @returns The snippet, or the original text if there is no match or query
 */
export function buildSnippet(text: string, searchQuery: string, radius = 80): string {
  const trimmedQuery = searchQuery.trim();
  if (!trimmedQuery) return text;

  const lowerText = text.toLowerCase();
  const lowerQuery = trimmedQuery.toLowerCase();
  const matchIndex = lowerText.indexOf(lowerQuery);

  if (matchIndex === -1) return text;

  const start = Math.max(0, matchIndex - radius);
  const end = Math.min(text.length, matchIndex + trimmedQuery.length + radius);
  const prefix = start > 0 ? "..." : "";
  const suffix = end < text.length ? "..." : "";

  return `${prefix}${text.slice(start, end)}${suffix}`;
}

type HighlightSpan = { text: string; termIndex: number; start: number };

export interface HighlightOptions {
  exactQuery?: boolean;
  activeMatchStart?: number;
  activeClassName?: string;
}

/**
 * Find the earliest, longest case-insensitive match among `terms` starting at or after
 * `fromIndex`. Longest-match-first at a given start position mirrors regex alternation
 * scanning left to right through the terms in order for ties.
 */
function findNextTermMatch(
  lowerText: string,
  lowerTerms: string[],
  fromIndex: number,
): { start: number; end: number; termIndex: number } | undefined {
  let best: { start: number; end: number; termIndex: number } | undefined;
  for (let index = fromIndex; index < lowerText.length; index += 1) {
    for (const [termIndex, term] of lowerTerms.entries()) {
      if (term.length === 0) continue;
      if (!lowerText.startsWith(term, index)) continue;
      const end = index + term.length;
      if (!best || end > best.end) best = { start: index, end, termIndex };
    }
    if (best) return best;
  }
  return best;
}

function splitHighlightSpans(text: string, terms: string[]): HighlightSpan[] {
  const lowerText = text.toLowerCase();
  const lowerTerms = terms.map((term) => term.toLowerCase());
  const spans: HighlightSpan[] = [];
  let cursor = 0;
  while (cursor < text.length) {
    const match = findNextTermMatch(lowerText, lowerTerms, cursor);
    if (!match) {
      spans.push({ text: text.slice(cursor), termIndex: -1, start: cursor });
      break;
    }
    if (match.start > cursor) spans.push({ text: text.slice(cursor, match.start), termIndex: -1, start: cursor });
    spans.push({ text: text.slice(match.start, match.end), termIndex: match.termIndex, start: match.start });
    cursor = match.end;
  }
  return spans;
}

export function highlightText(text: string, searchQuery: string, options: HighlightOptions = {}): React.ReactNode {
  const trimmedQuery = searchQuery.trim();
  if (!trimmedQuery) return text;

  const terms = options.exactQuery ? [trimmedQuery] : splitOnWhitespace(trimmedQuery);
  if (terms.length === 0) return text;

  const spans = splitHighlightSpans(text, terms);

  return spans.map((span, spanIndex) => {
    const key = `highlight-${spanIndex}-${span.text.substring(0, 10)}`;
    const isActiveMatch = span.termIndex !== -1 && span.start === options.activeMatchStart;
    return span.termIndex !== -1 ? (
      <mark
        key={key}
        className={`${getHighlightColor(span.termIndex)}${
          isActiveMatch ? ` ${options.activeClassName ?? "ring-2 ring-primary ring-offset-1"}` : ""
        }`}
      >
        {span.text}
      </mark>
    ) : (
      <span key={key}>{span.text}</span>
    );
  });
}
