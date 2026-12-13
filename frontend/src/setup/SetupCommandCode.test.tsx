import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { copyToClipboard } from "@/utils/clipboard";
import { SetupCommandCode } from "./SetupCommandCode";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: vi.fn(),
}));

vi.mock("shiki", () => ({
  getSingletonHighlighter: vi.fn(async () => ({
    codeToHtml: (code: string) => `<pre><code>${code}</code></pre>`,
  })),
}));

describe("SetupCommandCode copy feedback timer lifecycle", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("leaves no timer when unmounted while the copy is still pending", async () => {
    const { unmount } = render(<SetupCommandCode command="echo hi" />);
    const button = screen.getByRole("button", { name: "setup.handoff.copyCommand" });
    vi.useFakeTimers();
    let resolveCopy: () => void = () => {};
    vi.mocked(copyToClipboard).mockReturnValue(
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
    const { unmount } = render(<SetupCommandCode command="echo hi" />);
    const button = screen.getByRole("button", { name: "setup.handoff.copyCommand" });
    vi.useFakeTimers();
    vi.mocked(copyToClipboard).mockResolvedValue(undefined);
    await act(async () => {
      fireEvent.click(button);
    });
    expect(vi.getTimerCount()).toBe(1);

    unmount();

    expect(vi.getTimerCount()).toBe(0);
  });
});
