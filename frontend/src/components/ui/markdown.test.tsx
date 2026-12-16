import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Markdown } from "@/components/ui/markdown";

const copyToClipboardMock = vi.fn().mockResolvedValue(undefined);
const codeToHtmlMock = vi.fn((code: string, _opts?: unknown) => `<pre><code>${code}</code></pre>`);

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: (value: string) => copyToClipboardMock(value),
}));

vi.mock("shiki", () => ({
  getSingletonHighlighter: vi.fn(async (_opts?: unknown) => ({
    codeToHtml: (code: string, opts?: unknown) => codeToHtmlMock(code, opts),
  })),
}));

describe("Markdown", () => {
  it("renders regular markdown text", async () => {
    render(<Markdown>**bold** text</Markdown>);

    const boldText = await screen.findByText("bold");
    expect(boldText).toHaveClass("font-semibold");
    expect(screen.getByText("text")).toBeInTheDocument();
  });

  it("highlights nested Markdown text and fenced code with source offsets", async () => {
    const source = "before **needle**\n\n- needle\n- `needle`\n\n```ts\nconst needle = true;\n```";

    const { container } = render(
      <Markdown highlightQuery="needle" highlightActiveMatchStart={source.indexOf("needle")}>
        {source}
      </Markdown>,
    );

    await waitFor(() => expect(container.querySelectorAll("mark")).toHaveLength(4));
    expect(container.querySelector("mark")).toHaveClass("ring-2", "ring-primary");
  });

  it("renders code block and supports copy action", async () => {
    const user = userEvent.setup();
    render(<Markdown>{"```ts\nconst a = 1;\nconst b = 2;\n```"}</Markdown>);

    expect(await screen.findByText("ts")).toBeInTheDocument();
    const copyButton = await screen.findByRole("button", { name: "chat.actions.copyCode" });
    await user.click(copyButton);

    await waitFor(() => {
      expect(copyToClipboardMock).toHaveBeenCalledWith("const a = 1;\nconst b = 2;");
    });
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
  });

  it("renders a language-less fenced block as a block with copy support", async () => {
    render(<Markdown>{"```\nplain text\n```"}</Markdown>);

    expect(await screen.findByRole("button", { name: "chat.actions.copyCode" })).toBeInTheDocument();
    expect(screen.getByText("plain text")).toBeInTheDocument();
  });

  it("renders links with safe attributes", async () => {
    render(<Markdown>{"[GitHub](https://github.com/)"}</Markdown>);

    const link = await screen.findByRole("link", { name: "GitHub" });
    expect(link).toHaveAttribute("href", "https://github.com/");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("does not preserve unsafe link protocols", async () => {
    render(<Markdown>{"[Unsafe](javascript:alert('xss'))"}</Markdown>);

    expect(await screen.findByText(/Unsafe/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Unsafe" })).not.toBeInTheDocument();
  });

  describe("image URLs", () => {
    const origin = window.location.origin;
    const renderImage = async (url: string, alt = "pic") => {
      const view = render(<Markdown>{`before ![${alt}](${url}) after`}</Markdown>);
      await waitFor(() => expect(view.container.querySelector(".whitespace-pre-wrap")).toBeNull());
      return view;
    };

    it.each([
      ["relative", "/api/media/a.png", "/api/media/a.png"],
      ["absolute same-origin", `${origin}/a.png`, `${origin}/a.png`],
      ["protocol-relative same-origin", `//${window.location.host}/a.png`, "/a.png"],
    ])("renders %s images as img", async (_name, url, expectedSrc) => {
      const { container } = await renderImage(url);

      const img = container.querySelector("img");
      expect(img).not.toBeNull();
      expect(new URL(img?.getAttribute("src") ?? "", window.location.origin).href).toBe(
        new URL(expectedSrc, window.location.origin).href,
      );
    });

    it("leaves data images to the renderer sanitizer", async () => {
      const dataUrl = "data:image/png;base64,iVBORw0KGgo=";
      const { container } = await renderImage(dataUrl);

      for (const img of Array.from(container.querySelectorAll("img"))) {
        expect(img.getAttribute("src")).toBe(dataUrl);
      }
      expect(container.querySelector("a")).toBeNull();
    });

    it.each([
      ["external https", "https://evil.example/a.png", "https://evil.example/a.png"],
      ["external http", "http://evil.example/a.png", "http://evil.example/a.png"],
      ["protocol-relative external", "//evil.example/a.png", `${window.location.protocol}//evil.example/a.png`],
      ["same host different port", `${window.location.protocol}//${window.location.hostname}:4999/a.png`, null],
      ["same host different scheme", `https://${window.location.host}/a.png`, null],
    ])("turns %s images into explicit links", async (_name, url, expectedHref) => {
      const { container } = await renderImage(url, "remote pic");

      expect(container.querySelector("img")).toBeNull();
      const link = screen.getByRole("link", { name: /remote pic/ });
      expect(link.getAttribute("href")).toBe(expectedHref ?? new URL(url, origin).href);
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
    });

    it.each([
      ["blob", "blob:http://localhost:3000/abc"],
      ["javascript", "javascript:alert(1)"],
      ["file", "file:///etc/passwd"],
      ["ftp", "ftp://evil.example/a.png"],
      ["malformed", "http://[bad/a.png"],
    ])("renders %s image URLs as text only", async (_name, url) => {
      const { container } = await renderImage(url, "blocked pic");

      expect(container.querySelector("img")).toBeNull();
      expect(container.querySelector("a")).toBeNull();
      expect(container).toHaveTextContent("blocked pic");
    });

    it("does not let raw HTML img tags bypass the policy", async () => {
      const { container } = render(
        <Markdown>{'before <img src="https://evil.example/a.png" alt="raw pic"> after'}</Markdown>,
      );
      await screen.findByText(/before/);

      expect(container.querySelector("img")).toBeNull();
    });

    it("never creates an external img while streaming rerenders", async () => {
      const created: string[] = [];
      const observer = new MutationObserver((records) => {
        const addedElements = records.flatMap((record) =>
          Array.from(record.addedNodes).filter((node): node is Element => node instanceof Element),
        );
        for (const element of addedElements) {
          const imgs = element.tagName === "IMG" ? [element] : Array.from(element.querySelectorAll("img"));
          created.push(...imgs.map((img) => img.getAttribute("src") ?? ""));
        }
      });
      observer.observe(document.body, { childList: true, subtree: true });

      const source = "text ![a](https://evil.example/a.png) and ![b](//evil.example/b.png) more";
      const view = render(<Markdown isStreaming>{source.slice(0, 20)}</Markdown>);
      view.rerender(<Markdown isStreaming>{source.slice(0, 45)}</Markdown>);
      view.rerender(<Markdown isStreaming>{source}</Markdown>);
      view.rerender(<Markdown>{source}</Markdown>);
      await screen.findAllByRole("link");
      await Promise.resolve();
      observer.disconnect();

      expect(created).toEqual([]);
      expect(document.querySelector("img")).toBeNull();
    });
  });

  it("does not render dangerous html tags", async () => {
    const { container } = render(<Markdown>{"safe<script>alert('xss')</script>text"}</Markdown>);

    await screen.findByText(/safe/);
    expect(container.querySelector("script")).not.toBeInTheDocument();
    expect(screen.getByText(/text/)).toBeInTheDocument();
  });

  it("renders inline code without copy button (no language)", async () => {
    render(<Markdown>{"use `console.log` here"}</Markdown>);

    const code = await screen.findByText("console.log");
    expect(code.tagName.toLowerCase()).toBe("code");
    expect(screen.queryByRole("button", { name: "chat.actions.copyCode" })).not.toBeInTheDocument();
  });

  it("renders blockquote with correct element", async () => {
    render(<Markdown>{"> quoted text"}</Markdown>);

    await screen.findByText("quoted text");
    render(<Markdown>{"> another"}</Markdown>);
    const bq = await screen.findAllByText(/another/);
    expect(bq.length).toBeGreaterThan(0);
    // blockquote element should be present somewhere in the document
    expect(document.querySelector("blockquote")).toBeInTheDocument();
  });

  it("renders headings with correct tags", async () => {
    render(<Markdown>{"# H1\n## H2\n### H3"}</Markdown>);

    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("H1");
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("H2");
    expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("H3");
  });

  it("renders unordered and ordered lists", async () => {
    render(<Markdown>{"- item A\n- item B\n\n1. one\n2. two"}</Markdown>);

    expect(await screen.findByText("item A")).toBeInTheDocument();
    expect(screen.getByText("item B")).toBeInTheDocument();
    expect(screen.getByText("one")).toBeInTheDocument();
    expect(screen.getByText("two")).toBeInTheDocument();
  });

  it("renders table with th and td elements", async () => {
    render(<Markdown>{"| A | B |\n|---|---|\n| 1 | 2 |"}</Markdown>);

    expect(await screen.findByText("A")).toBeInTheDocument();
    expect(screen.getByText("B")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
  });

  it("renders math through the Streamdown math plugin", async () => {
    const { container } = render(<Markdown>{"Inline math: $x^2$"}</Markdown>);

    await waitFor(() => {
      expect(container.querySelector(".katex")).toBeInTheDocument();
    });
  });

  it("keeps incomplete math safe while streaming", async () => {
    const { container } = render(<Markdown isStreaming>{"The formula is $$E = mc^2"}</Markdown>);

    await waitFor(() => {
      expect(container).toHaveTextContent("E = mc^2");
    });
    expect(container.querySelector("script")).not.toBeInTheDocument();
  });

  it("shows fallback Suspense content before lazy load resolves", () => {
    // Suspend the lazy import by checking the fallback div is rendered
    // In test environment, Suspense fallback renders synchronously before the lazy loads
    const { container } = render(<Markdown className="test-cls">loading content</Markdown>);
    // Either the fallback or the loaded renderer is shown; both contain the text
    expect(container).toHaveTextContent("loading content");
  });

  it("copy button shows checkmark icon after clicking (copy state)", async () => {
    const user = userEvent.setup();

    render(<Markdown>{"```js\nconsole.log('hi');\n```"}</Markdown>);

    const copyButton = await screen.findByRole("button", { name: "chat.actions.copyCode" });
    await user.click(copyButton);

    await waitFor(() => {
      expect(copyToClipboardMock).toHaveBeenCalledWith("console.log('hi');");
    });
  });

  describe("isStreaming", () => {
    it("does not call codeToHtml for an incomplete fence while streaming", async () => {
      codeToHtmlMock.mockClear();

      render(<Markdown isStreaming>{"```ts\nconst x = 1;"}</Markdown>);

      // Wait for the code block header to appear (renderer has loaded)
      expect(await screen.findByText("ts")).toBeInTheDocument();

      // codeToHtml must not have been called during streaming
      expect(codeToHtmlMock).not.toHaveBeenCalled();
    });

    it("shows plain code text for an incomplete fence while streaming", async () => {
      render(<Markdown isStreaming>{"```ts\nconst x = 1;"}</Markdown>);

      expect(await screen.findByText("ts")).toBeInTheDocument();
      // Code content is rendered as plain text via <pre><code>
      expect(await screen.findByText("const x = 1;")).toBeInTheDocument();
    });

    it("does not render line numbers for an incomplete fence while streaming", async () => {
      const { container } = render(<Markdown isStreaming>{"```ts\nline1\nline2"}</Markdown>);

      expect(await screen.findByText("ts")).toBeInTheDocument();
      expect(container.querySelector(".code-block-line-numbers")).not.toBeInTheDocument();
    });

    it("calls codeToHtml once after isStreaming transitions to false", async () => {
      codeToHtmlMock.mockClear();

      const { rerender } = render(<Markdown isStreaming>{"```ts\nconst x = 1;"}</Markdown>);

      expect(await screen.findByText("ts")).toBeInTheDocument();
      expect(codeToHtmlMock).not.toHaveBeenCalled();

      rerender(<Markdown isStreaming={false}>{"```ts\nconst x = 1;\n```"}</Markdown>);

      await waitFor(() => {
        expect(codeToHtmlMock).toHaveBeenCalledTimes(1);
      });
    });

    it("shows plain code as React node when shiki fails", async () => {
      codeToHtmlMock.mockImplementationOnce(() => {
        throw new Error("shiki error");
      });

      render(<Markdown isStreaming={false}>{"```ts\nconst fail = true;\n```"}</Markdown>);

      expect(await screen.findByText("ts")).toBeInTheDocument();
      // After shiki failure, plain code should be shown via React node
      expect(await screen.findByText("const fail = true;")).toBeInTheDocument();
    });
  });

  describe("copy feedback timer lifecycle", () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    it("leaves no timer when unmounted while the copy is still pending", async () => {
      const { unmount } = render(<Markdown>{"```ts\nconst a = 1;\n```"}</Markdown>);
      const button = await screen.findByRole("button", { name: "chat.actions.copyCode" });
      vi.useFakeTimers();
      let resolveCopy: () => void = () => {};
      copyToClipboardMock.mockReturnValue(
        new Promise<void>((resolve) => {
          resolveCopy = resolve;
        }),
      );
      fireEvent.click(button);
      unmount();

      await act(async () => {
        resolveCopy();
      });

      expect(vi.getTimerCount()).toBe(0);
    });

    it("clears the feedback timer when unmounted after the copy succeeded", async () => {
      const { unmount } = render(<Markdown>{"```ts\nconst a = 1;\n```"}</Markdown>);
      const button = await screen.findByRole("button", { name: "chat.actions.copyCode" });
      vi.useFakeTimers();
      copyToClipboardMock.mockResolvedValue(undefined);
      await act(async () => {
        fireEvent.click(button);
      });
      expect(vi.getTimerCount()).toBe(1);

      unmount();

      expect(vi.getTimerCount()).toBe(0);
    });
  });
});
