import { CHAT_TITLE_MAX_LENGTH } from "@/types/api/contracts.gen";

const BULLET_CHARS = new Set(["-", "*", "\u2022", "\u2023", "\u25CF", "\u25E6", "\u2043"]);
const NUMBERED_SEPARATOR_CHARS = new Set([
  ".",
  ")",
  "]",
  ":",
  ",",
  "-",
  "\uFF09",
  "\uFF0E",
  "\uFF1A",
  "\uFF3D",
  "\uFF5D",
  "\u3001",
  "\u3002",
]);
const isAsciiDigit = (char: string): boolean => char >= "0" && char <= "9";
const isAsciiLetter = (char: string): boolean => (char >= "A" && char <= "Z") || (char >= "a" && char <= "z");
const isWhitespaceChar = (char: string): boolean => char.trim().length === 0;

/** Strips a leading run of bullet characters (e.g. "- ", "* ", "\u2022 ") followed by whitespace or end of line. */
const stripBulletPrefix = (line: string): string | null => {
  const chars = [...line];
  let index = 0;
  while (index < chars.length && BULLET_CHARS.has(chars[index])) index += 1;
  if (index === 0) return null;
  if (index < chars.length && !isWhitespaceChar(chars[index])) return null;
  while (index < chars.length && isWhitespaceChar(chars[index])) index += 1;
  return chars.slice(index).join("");
};

/** Strips a leading "1." / "2)" / "A:" style numbered or lettered prefix followed by optional whitespace. */
const stripNumberedPrefix = (line: string): string | null => {
  const chars = [...line];
  let index = 0;
  if (isAsciiDigit(chars[0])) {
    while (index < chars.length && isAsciiDigit(chars[index])) index += 1;
  } else if (chars.length > 0 && isAsciiLetter(chars[0])) {
    index = 1;
  } else {
    return null;
  }
  if (index >= chars.length || !NUMBERED_SEPARATOR_CHARS.has(chars[index])) return null;
  index += 1;
  while (index < chars.length && isWhitespaceChar(chars[index])) index += 1;
  return chars.slice(index).join("");
};

const stripListPrefix = (rawLine: string): string => {
  const line = rawLine.trimStart();
  return stripBulletPrefix(line) ?? stripNumberedPrefix(line) ?? line;
};

const QUOTE_CHARS = new Set(['"', "'"]);

const stripWrappingQuotes = (value: string): string => {
  const withoutLeading = value.length > 0 && QUOTE_CHARS.has(value[0]) ? value.slice(1) : value;
  return withoutLeading.length > 0 && QUOTE_CHARS.has(withoutLeading[withoutLeading.length - 1])
    ? withoutLeading.slice(0, -1)
    : withoutLeading;
};

/** Shared normalization for generated titles and deterministic Decision titles: list/quote prefixes and max length. */
export const normalizeTitleCandidate = (rawLine: string): string | null => {
  const withoutListPrefix = stripListPrefix(rawLine);
  const withoutWrappingQuotes = stripWrappingQuotes(withoutListPrefix);
  const trimmed = withoutWrappingQuotes.trim();
  if (!trimmed) return null;

  if (trimmed.length <= CHAT_TITLE_MAX_LENGTH) return trimmed;
  return `${trimmed.slice(0, CHAT_TITLE_MAX_LENGTH - 3).trimEnd()}...`.trim();
};
