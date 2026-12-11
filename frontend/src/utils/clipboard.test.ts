import { fireEvent, render, screen } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { copyToClipboard } from "./clipboard";

describe("copyToClipboard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uses navigator clipboard when available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    await copyToClipboard("hello");

    expect(writeText).toHaveBeenCalledWith("hello");
  });

  it("falls back to a temporary textarea", async () => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    Object.defineProperty(document, "execCommand", {
      configurable: true,
      value: vi.fn().mockReturnValue(true),
    });

    await copyToClipboard("fallback");

    expect(document.execCommand).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).not.toBeInTheDocument();
  });

  it("rejects when the fallback reports that copying failed", async () => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    Object.defineProperty(document, "execCommand", {
      configurable: true,
      value: vi.fn().mockReturnValue(false),
    });

    await expect(copyToClipboard("fallback")).rejects.toThrow("Clipboard copy failed");
    expect(document.querySelector("textarea")).not.toBeInTheDocument();
  });

  it("rejects and removes the temporary textarea when the fallback throws", async () => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    const failure = new Error("copy unavailable");
    Object.defineProperty(document, "execCommand", {
      configurable: true,
      value: vi.fn().mockImplementation(() => {
        throw failure;
      }),
    });

    await expect(copyToClipboard("fallback")).rejects.toBe(failure);
    expect(document.querySelector("textarea")).not.toBeInTheDocument();
  });

  it("keeps the fallback textarea focused inside an open modal dialog", async () => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    const execCommand = vi.fn(() => {
      const textarea = document.querySelector("[role='dialog'] textarea");
      if (!(textarea instanceof HTMLTextAreaElement)) {
        throw new Error("Expected a temporary textarea inside the open dialog");
      }
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(0);
      expect(textarea.selectionEnd).toBe("test-api-key".length);
      return true;
    });
    Object.defineProperty(document, "execCommand", {
      configurable: true,
      value: execCommand,
    });

    const { unmount } = render(
      createElement(
        Dialog,
        { open: true },
        createElement(
          DialogContent,
          null,
          createElement(
            "button",
            {
              type: "button",
              onClick: () => {
                copyPromise = copyToClipboard("test-api-key");
              },
            },
            "Copy API key",
          ),
        ),
      ),
    );
    let copyPromise: Promise<void> | undefined;
    const button = screen.getByRole("button", { name: "Copy API key" });
    button.focus();
    fireEvent.click(button);
    await copyPromise;

    expect(execCommand).toHaveBeenCalledWith("copy");
    expect(document.querySelector("[role='dialog'] textarea")).not.toBeInTheDocument();
    unmount();
  });
});
