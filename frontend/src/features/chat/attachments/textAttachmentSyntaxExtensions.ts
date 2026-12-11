import { css } from "@codemirror/lang-css";
import { html } from "@codemirror/lang-html";
import { javascript } from "@codemirror/lang-javascript";
import { json } from "@codemirror/lang-json";
import { markdown } from "@codemirror/lang-markdown";
import { python } from "@codemirror/lang-python";
import { sql } from "@codemirror/lang-sql";
import { yaml } from "@codemirror/lang-yaml";
import { StreamLanguage } from "@codemirror/language";
import { diff } from "@codemirror/legacy-modes/mode/diff";
import { shell } from "@codemirror/legacy-modes/mode/shell";
import type { Extension } from "@uiw/react-codemirror";
import type { TextAttachmentSyntax } from "./textAttachmentSyntax";

/**
 * Resolves the CodeMirror language extension for a syntax. Kept separate
 * from textAttachmentSyntax.ts so the language packages stay behind the
 * editable-body lazy import.
 */
export const resolveTextAttachmentSyntaxExtension = (syntax: TextAttachmentSyntax): Extension[] => {
  switch (syntax) {
    case "plainText":
      return [];
    case "markdown":
      return [markdown()];
    case "json":
      return [json()];
    case "yaml":
      return [yaml()];
    case "javascript":
      return [javascript()];
    case "typescript":
      return [javascript({ typescript: true })];
    case "python":
      return [python()];
    case "html":
      return [html()];
    case "css":
      return [css()];
    case "sql":
      return [sql()];
    case "shell":
      return [StreamLanguage.define(shell)];
    case "diff":
      return [StreamLanguage.define(diff)];
    default:
      syntax satisfies never;
      return [];
  }
};
