import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import type { KeyboardShortcutConfig } from "@/types/keyboard";
import { useKeyboardShortcuts } from "./useKeyboardShortcuts";

type VoidFn = () => void;

describe("useKeyboardShortcuts IME composition", () => {
  let mockAction: Mock<VoidFn>;

  beforeEach(() => {
    mockAction = vi.fn<VoidFn>();
    vi.clearAllMocks();

    Object.defineProperty(document, "activeElement", {
      value: document.body,
      writable: true,
      configurable: true,
    });
  });

  it("should not execute action when the key event is part of IME composition", () => {
    const shortcuts: KeyboardShortcutConfig[] = [
      {
        key: "Escape",
        action: mockAction,
      },
    ];

    renderHook(() => useKeyboardShortcuts({ shortcuts }));

    const event = new KeyboardEvent("keydown", {
      key: "Escape",
      bubbles: true,
      cancelable: true,
      isComposing: true,
    });
    document.dispatchEvent(event);

    expect(mockAction).not.toHaveBeenCalled();
  });

  it("should execute action when the key event is not part of IME composition", () => {
    const shortcuts: KeyboardShortcutConfig[] = [
      {
        key: "Escape",
        action: mockAction,
      },
    ];

    renderHook(() => useKeyboardShortcuts({ shortcuts }));

    const event = new KeyboardEvent("keydown", {
      key: "Escape",
      bubbles: true,
      cancelable: true,
      isComposing: false,
    });
    document.dispatchEvent(event);

    expect(mockAction).toHaveBeenCalledTimes(1);
  });
});
