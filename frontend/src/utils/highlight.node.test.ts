import type React from "react";
import { isValidElement } from "react";
import { describe, expect, it } from "vitest";
import { buildSnippet, getHighlightColor, HIGHLIGHT_COLORS, highlightText } from "./highlight";

/** Extracts { text, isMatch } from the React nodes produced by highlightText for assertions. */
function toHighlightSpans(node: React.ReactNode): { text: string; isMatch: boolean }[] {
  const nodes = Array.isArray(node) ? node : [node];
  return nodes.map((element) => {
    if (!isValidElement<{ children: React.ReactNode }>(element)) {
      return { text: String(element), isMatch: false };
    }
    return { text: String(element.props.children), isMatch: element.type === "mark" };
  });
}

describe("highlight utilities", () => {
  describe("HIGHLIGHT_COLORS", () => {
    it("should have 8 colors", () => {
      expect(HIGHLIGHT_COLORS).toHaveLength(8);
    });

    it("should include light and dark mode classes", () => {
      for (const color of HIGHLIGHT_COLORS) {
        expect(color).toMatch(/^bg-\w+-\d+ dark:bg-\w+-\d+$/);
      }
    });
  });

  describe("getHighlightColor", () => {
    it("should return the first color for index 0", () => {
      expect(getHighlightColor(0)).toBe("bg-yellow-200 dark:bg-yellow-800");
    });

    it("should return the second color for index 1", () => {
      expect(getHighlightColor(1)).toBe("bg-blue-200 dark:bg-blue-800");
    });

    it("should wrap around after 8 colors", () => {
      expect(getHighlightColor(8)).toBe(getHighlightColor(0));
      expect(getHighlightColor(9)).toBe(getHighlightColor(1));
    });

    it("should handle large indices", () => {
      expect(getHighlightColor(100)).toBe(getHighlightColor(100 % 8));
    });
  });

  describe("highlightText", () => {
    it("should return the original text when the query is empty", () => {
      expect(highlightText("hello world", "")).toBe("hello world");
      expect(highlightText("hello world", "   ")).toBe("hello world");
    });

    it("should return an unmatched span when there is no match", () => {
      const spans = toHighlightSpans(highlightText("hello world", "missing"));
      expect(spans).toEqual([{ text: "hello world", isMatch: false }]);
    });

    it("should highlight a single case-insensitive match", () => {
      const spans = toHighlightSpans(highlightText("Hello world", "hello"));
      expect(spans).toEqual([
        { text: "Hello", isMatch: true },
        { text: " world", isMatch: false },
      ]);
    });

    it("should highlight multiple terms with independent colors", () => {
      const spans = toHighlightSpans(highlightText("TypeScript React", "type react"));
      expect(spans).toEqual([
        { text: "Type", isMatch: true },
        { text: "Script ", isMatch: false },
        { text: "React", isMatch: true },
      ]);
    });

    it("should treat regex special characters in the query as literal text", () => {
      const spans = toHighlightSpans(highlightText("a (test) [case]", "(test)"));
      expect(spans).toEqual([
        { text: "a ", isMatch: false },
        { text: "(test)", isMatch: true },
        { text: " [case]", isMatch: false },
      ]);
    });

    it("should not match across separate occurrences twice when terms overlap", () => {
      const spans = toHighlightSpans(highlightText("aaa", "aa"));
      expect(spans).toEqual([
        { text: "aa", isMatch: true },
        { text: "a", isMatch: false },
      ]);
    });
  });

  describe("buildSnippet", () => {
    it("should return the original text when the query is empty", () => {
      expect(buildSnippet("hello world", "")).toBe("hello world");
      expect(buildSnippet("hello world", "   ")).toBe("hello world");
    });

    it("should return the original text when there is no match", () => {
      expect(buildSnippet("hello world", "missing")).toBe("hello world");
    });

    it("should return the text unchanged when the match plus radius covers the whole text", () => {
      expect(buildSnippet("hello world", "world", 80)).toBe("hello world");
    });

    it("should add an ellipsis prefix when truncating before the match", () => {
      const text = `${"a".repeat(100)}target${"b".repeat(100)}`;
      const snippet = buildSnippet(text, "target", 10);
      expect(snippet.startsWith("...")).toBe(true);
      expect(snippet).toContain("target");
    });

    it("should add an ellipsis suffix when truncating after the match", () => {
      const text = `target${"b".repeat(100)}`;
      const snippet = buildSnippet(text, "target", 10);
      expect(snippet.endsWith("...")).toBe(true);
      expect(snippet.startsWith("...")).toBe(false);
    });

    it("should match case-insensitively", () => {
      const text = `${"a".repeat(100)}TARGET${"b".repeat(100)}`;
      const snippet = buildSnippet(text, "target", 10);
      expect(snippet).toContain("TARGET");
    });
  });
});
