import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { JsonCode } from "./json-code";

// Shiki's WASM engine cannot load under jsdom.
vi.mock("shiki", () => ({
  getSingletonHighlighter: async () => ({
    codeToHtml: (code: string, { lang }: { lang: string }) => `<pre><code>${lang} highlighted ${code}</code></pre>`,
  }),
}));

describe("JsonCode", () => {
  it("shows the plain text first, then the JSON highlight of the current value", async () => {
    const { rerender } = render(<JsonCode code="[1]" />);
    expect(screen.getByText("[1]")).toBeInTheDocument();
    expect(await screen.findByText("json highlighted [1]")).toBeInTheDocument();

    rerender(<JsonCode code="[2]" />);
    expect(screen.queryByText("json highlighted [1]")).not.toBeInTheDocument();
    expect(await screen.findByText("json highlighted [2]")).toBeInTheDocument();
  });
});
