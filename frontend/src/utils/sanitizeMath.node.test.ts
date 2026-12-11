import { describe, expect, it } from "vitest";
import { sanitizeMathDelimiters } from "./sanitizeMath";

describe("sanitizeMathDelimiters", () => {
  describe("block math ($$)", () => {
    it("returns content unchanged when block math is balanced", () => {
      expect(sanitizeMathDelimiters("$$x^2$$")).toBe("$$x^2$$");
    });

    it("closes unclosed opening $$", () => {
      expect(sanitizeMathDelimiters("$$x^2")).toBe("$$x^2$$");
    });

    it("closes unclosed $$ when there is surrounding text", () => {
      expect(sanitizeMathDelimiters("hello $$\\frac{1}{2}")).toBe("hello $$\\frac{1}{2}$$");
    });

    it("does not modify content with multiple balanced $$ pairs", () => {
      expect(sanitizeMathDelimiters("$$a$$ and $$b$$")).toBe("$$a$$ and $$b$$");
    });

    it("closes the third unclosed $$ in three-delimiter content", () => {
      const result = sanitizeMathDelimiters("$$a$$ and $$b");
      expect(result).toBe("$$a$$ and $$b$$");
    });
  });

  describe("inline math ($)", () => {
    it("returns content unchanged when inline math is balanced", () => {
      expect(sanitizeMathDelimiters("price is $x$ dollars")).toBe("price is $x$ dollars");
    });

    it("closes unclosed inline $", () => {
      expect(sanitizeMathDelimiters("the value is $x")).toBe("the value is $x$");
    });

    it("does not count $$ as two inline $ characters", () => {
      // $$x^2$$ has a balanced block pair; no inline $ issue
      expect(sanitizeMathDelimiters("$$x^2$$")).toBe("$$x^2$$");
    });

    it("handles mixed block and inline: unclosed inline after balanced block", () => {
      // Balanced $$...$$ then unclosed inline $
      expect(sanitizeMathDelimiters("$$a$$ and $b")).toBe("$$a$$ and $b$");
    });
  });

  describe("no math content", () => {
    it("returns plain text unchanged", () => {
      expect(sanitizeMathDelimiters("hello world")).toBe("hello world");
    });

    it("returns empty string unchanged", () => {
      expect(sanitizeMathDelimiters("")).toBe("");
    });
  });
});
