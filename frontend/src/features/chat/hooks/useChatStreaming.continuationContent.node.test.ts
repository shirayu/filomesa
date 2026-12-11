import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { mergeContinuationContent } from "./useChatStreaming.continuationContent";

interface ContinuationOverlapFixture {
  case: string;
  input: {
    prefix: string;
    provider_content: string;
    provider_chunks?: string[];
  };
  expected: {
    content: string;
  };
}

const continuationOverlapFixtures: ContinuationOverlapFixture[] = JSON.parse(
  fs.readFileSync(path.resolve(process.cwd(), "tests/fixtures/chat_boundary/continuation_overlap.json"), "utf8"),
);

describe("mergeContinuationContent", () => {
  it.each(continuationOverlapFixtures)("$case matches shared chat boundary fixture", (fixture) => {
    expect(mergeContinuationContent(fixture.input.prefix, fixture.input.provider_content)).toBe(
      fixture.expected.content,
    );
    if (fixture.input.provider_chunks) {
      expect(mergeContinuationContent(fixture.input.prefix, fixture.input.provider_chunks.join(""))).toBe(
        fixture.expected.content,
      );
    }
  });

  it("folds full prefix repeat", () => {
    expect(mergeContinuationContent("Info is", "Info is meaningful")).toBe("Info is meaningful");
  });

  it("folds partial overlap", () => {
    expect(mergeContinuationContent("abc", "bcdef")).toBe("abcdef");
    expect(mergeContinuationContent("abc", "bc")).toBe("abc");
  });

  it("preserves suffix-only provider content", () => {
    expect(mergeContinuationContent("Edited prefix", " suffix")).toBe("Edited prefix suffix");
  });

  it("keeps markup as provider text because tag normalization belongs to the backend", () => {
    expect(mergeContinuationContent("that i", "<think>that i am ")).toBe("that i<think>that i am ");
  });

  it("handles empty prefix or provider content", () => {
    expect(mergeContinuationContent("", "generated")).toBe("generated");
    expect(mergeContinuationContent("Prefix", "")).toBe("Prefix");
  });

  it("handles long repeated prefixes without quadratic scanning", () => {
    const prefix = `${"0123456789".repeat(4000)}boundary`;
    expect(mergeContinuationContent(prefix, "boundary and suffix")).toBe(`${prefix} and suffix`);
  });
});
