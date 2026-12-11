/**
 * Closed set of syntaxes the text attachment editor supports. This is a
 * frontend-only UI concern: it is never sent to the backend or stored on
 * TextAttachmentPart/AttachedTextFile.
 */
export type TextAttachmentSyntax =
  | "plainText"
  | "markdown"
  | "json"
  | "yaml"
  | "javascript"
  | "typescript"
  | "python"
  | "html"
  | "css"
  | "sql"
  | "shell"
  | "diff";

export const TEXT_ATTACHMENT_SYNTAXES: readonly TextAttachmentSyntax[] = [
  "plainText",
  "markdown",
  "json",
  "yaml",
  "javascript",
  "typescript",
  "python",
  "html",
  "css",
  "sql",
  "shell",
  "diff",
];

const EXTENSION_SYNTAX_MAP: Record<string, TextAttachmentSyntax> = {
  txt: "plainText",
  log: "plainText",
  env: "plainText",
  ini: "plainText",
  md: "markdown",
  markdown: "markdown",
  mdx: "markdown",
  json: "json",
  yaml: "yaml",
  yml: "yaml",
  js: "javascript",
  jsx: "javascript",
  ts: "typescript",
  tsx: "typescript",
  py: "python",
  html: "html",
  htm: "html",
  css: "css",
  sql: "sql",
  sh: "shell",
  bash: "shell",
  zsh: "shell",
  diff: "diff",
  patch: "diff",
};

/**
 * Search aliases for the syntax combobox (TextAttachmentSyntaxCombobox), so
 * typing a common abbreviation (e.g. "md", "ts", "py") surfaces the matching
 * syntax even though its i18n label spells out the full name. Purely a
 * frontend search-matching concern: not related to file extension inference
 * (inferTextAttachmentSyntax) or i18n label resolution, which stays inline
 * at call sites per the project's dynamic-i18n-key lint constraint.
 */
export const TEXT_ATTACHMENT_SYNTAX_ALIASES: Record<TextAttachmentSyntax, readonly string[]> = {
  plainText: ["txt", "text", "plain"],
  markdown: ["md", "mdx"],
  json: [],
  yaml: ["yml"],
  javascript: ["js", "jsx"],
  typescript: ["ts", "tsx"],
  python: ["py"],
  html: ["htm"],
  css: [],
  sql: [],
  shell: ["sh", "bash", "zsh"],
  diff: ["patch"],
};

const SPECIAL_FILENAME_SYNTAX_MAP: Record<string, TextAttachmentSyntax> = {
  dockerfile: "shell",
  ".gitignore": "plainText",
  ".npmrc": "plainText",
  ".editorconfig": "plainText",
};

/**
 * Infers the initial syntax from a filename: special filenames are matched
 * first (a naive extension split would otherwise misread ".gitignore" as an
 * extension "gitignore"), then the extension map, falling back to plain text
 * for anything unrecognized.
 */
export const inferTextAttachmentSyntax = (filename: string): TextAttachmentSyntax => {
  const lowerName = filename.toLowerCase();
  const specialMatch = SPECIAL_FILENAME_SYNTAX_MAP[lowerName];
  if (specialMatch) return specialMatch;

  const lastDotIndex = lowerName.lastIndexOf(".");
  if (lastDotIndex <= 0) return "plainText";

  const extension = lowerName.slice(lastDotIndex + 1);
  return EXTENSION_SYNTAX_MAP[extension] ?? "plainText";
};
