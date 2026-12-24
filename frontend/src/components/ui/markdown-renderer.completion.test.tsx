import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import MarkdownRenderer from "./markdown-renderer";

// Shiki's WASM engine cannot load under jsdom.
vi.mock("shiki", () => ({ getSingletonHighlighter: () => new Promise(() => {}) }));

const renderMarkdown = async (markdown: string) => {
  const { container } = render(<MarkdownRenderer>{markdown}</MarkdownRenderer>);
  await waitFor(() => expect(container.textContent).not.toBe(""));
  return container;
};

describe("MarkdownRenderer incomplete markdown", () => {
  it.each(['{"a": 1}', '{"$ref": 1}', '{"price": "$5"}', '{"a": "$x$"}', "echo $$"])(
    "shows a fenced block containing %s unchanged",
    async (code) => {
      const container = await renderMarkdown(`\`\`\`json\n${code}\n\`\`\``);

      expect(container.querySelector("code")?.textContent).toBe(code);
    },
  );

  it("does not append a delimiter to a lone dollar sign in prose", async () => {
    const container = await renderMarkdown("costs $5");

    expect(container.textContent).toBe("costs $5");
    expect(container.querySelector(".katex")).toBeNull();
  });

  it("still closes an unfinished block formula", async () => {
    const container = await renderMarkdown("$$\nx+1");

    await waitFor(() => expect(container.querySelector(".katex")).not.toBeNull());
  });
});
