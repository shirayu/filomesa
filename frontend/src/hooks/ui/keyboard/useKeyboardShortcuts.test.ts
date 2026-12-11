import { fireEvent, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import type { KeyboardShortcutConfig } from "@/types/keyboard";
import { useKeyboardShortcuts } from "./useKeyboardShortcuts";

type VoidFn = () => void;
type BoolFn = () => boolean;

describe("useKeyboardShortcuts", () => {
  let mockAction: Mock<VoidFn>;
  let mockCondition: Mock<BoolFn>;

  beforeEach(() => {
    mockAction = vi.fn<VoidFn>();
    mockCondition = vi.fn<BoolFn>();
    mockCondition.mockReturnValue(true);
    vi.clearAllMocks();

    // Reset activeElement
    Object.defineProperty(document, "activeElement", {
      value: document.body,
      writable: true,
      configurable: true,
    });
  });

  describe("Basic functionality", () => {
    it("should execute action when matching key is pressed", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should not execute action for non-matching keys", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F3" });
      fireEvent.keyDown(document, { key: "Enter" });

      expect(mockAction).not.toHaveBeenCalled();
    });

    it("should handle multiple shortcuts", () => {
      const mockAction2 = vi.fn<VoidFn>();
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
        {
          key: "Escape",
          action: mockAction2,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });
      expect(mockAction).toHaveBeenCalledTimes(1);
      expect(mockAction2).not.toHaveBeenCalled();

      fireEvent.keyDown(document, { key: "Escape" });
      expect(mockAction).toHaveBeenCalledTimes(1);
      expect(mockAction2).toHaveBeenCalledTimes(1);
    });
  });

  describe("Modifier keys", () => {
    it("matches lowercase character keys for Ctrl shortcuts in editable elements", () => {
      const input = document.createElement("input");
      document.body.appendChild(input);
      Object.defineProperty(document, "activeElement", {
        value: input,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "f",
          ctrlKey: true,
          allowInEditable: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      const event = new KeyboardEvent("keydown", {
        key: "f",
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      });
      document.dispatchEvent(event);

      expect(mockAction).toHaveBeenCalledTimes(1);
      expect(event.defaultPrevented).toBe(true);

      document.body.removeChild(input);
    });

    it("should match Ctrl+key combinations", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "i",
          ctrlKey: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "i", ctrlKey: true });
      expect(mockAction).toHaveBeenCalledTimes(1);

      // Should not match without Ctrl
      fireEvent.keyDown(document, { key: "i" });
      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should match Alt+key combinations", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "a",
          altKey: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "a", altKey: true });
      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should match Shift+key combinations", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "A",
          shiftKey: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "A", shiftKey: true });
      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should match Meta+key combinations", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "k",
          metaKey: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "k", metaKey: true });
      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should require exact modifier match", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "i",
          ctrlKey: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      // Should not match with additional modifiers
      fireEvent.keyDown(document, { key: "i", ctrlKey: true, shiftKey: true });
      expect(mockAction).not.toHaveBeenCalled();
    });
  });

  describe("Conditions", () => {
    it("should execute action when condition returns true", () => {
      mockCondition.mockReturnValue(true);
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
          condition: mockCondition,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockCondition).toHaveBeenCalledTimes(1);
      expect(mockAction).toHaveBeenCalledTimes(1);
    });

    it("should not execute action when condition returns false", () => {
      mockCondition.mockReturnValue(false);
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
          condition: mockCondition,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockCondition).toHaveBeenCalledTimes(1);
      expect(mockAction).not.toHaveBeenCalled();
    });
  });

  describe("Editable element handling", () => {
    it("should not execute action when typing in input element", () => {
      const input = document.createElement("input");
      document.body.appendChild(input);
      Object.defineProperty(document, "activeElement", {
        value: input,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).not.toHaveBeenCalled();

      document.body.removeChild(input);
    });

    it("should not execute action when typing in textarea element", () => {
      const textarea = document.createElement("textarea");
      document.body.appendChild(textarea);
      Object.defineProperty(document, "activeElement", {
        value: textarea,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).not.toHaveBeenCalled();

      document.body.removeChild(textarea);
    });

    it("should not execute action when element is contentEditable", () => {
      const div = document.createElement("div");
      div.contentEditable = "true";
      document.body.appendChild(div);
      Object.defineProperty(document, "activeElement", {
        value: div,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).not.toHaveBeenCalled();

      document.body.removeChild(div);
    });

    it("should execute action in editable element when allowInEditable is true", () => {
      const input = document.createElement("input");
      document.body.appendChild(input);
      Object.defineProperty(document, "activeElement", {
        value: input,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
          allowInEditable: true,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).toHaveBeenCalledTimes(1);

      document.body.removeChild(input);
    });

    it("should execute allowInEditable shortcuts before an editable element stops propagation", () => {
      const input = document.createElement("input");
      document.body.appendChild(input);
      Object.defineProperty(document, "activeElement", {
        value: input,
        writable: true,
      });
      input.addEventListener("keydown", (event) => event.stopPropagation());

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "f",
          ctrlKey: true,
          allowInEditable: true,
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      input.dispatchEvent(
        new KeyboardEvent("keydown", {
          key: "f",
          ctrlKey: true,
          bubbles: true,
          cancelable: true,
        }),
      );

      expect(mockAction).toHaveBeenCalledTimes(1);

      document.body.removeChild(input);
    });

    it("should execute action when not in editable element", () => {
      Object.defineProperty(document, "activeElement", {
        value: document.body,
        writable: true,
      });

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).toHaveBeenCalledTimes(1);
    });
  });

  describe("preventDefault handling", () => {
    it("should prevent default by default", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      const event = new KeyboardEvent("keydown", {
        key: "F2",
        bubbles: true,
        cancelable: true,
      });
      const preventDefaultSpy = vi.spyOn(event, "preventDefault");

      document.dispatchEvent(event);

      expect(preventDefaultSpy).toHaveBeenCalled();
    });

    it("should not prevent default when preventDefault is false", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
          preventDefault: false,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      const event = new KeyboardEvent("keydown", {
        key: "F2",
        bubbles: true,
        cancelable: true,
      });
      const preventDefaultSpy = vi.spyOn(event, "preventDefault");

      document.dispatchEvent(event);

      expect(preventDefaultSpy).not.toHaveBeenCalled();
    });
  });

  describe("Hook options", () => {
    it("should not register shortcuts when enabled is false", () => {
      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      renderHook(() => useKeyboardShortcuts({ shortcuts, enabled: false }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).not.toHaveBeenCalled();
    });

    it("should handle empty shortcuts array", () => {
      const shortcuts: KeyboardShortcutConfig[] = [];

      renderHook(() => useKeyboardShortcuts({ shortcuts }));

      fireEvent.keyDown(document, { key: "F2" });

      expect(mockAction).not.toHaveBeenCalled();
    });
  });

  describe("Cleanup", () => {
    it("should remove event listener on unmount", () => {
      const addEventListenerSpy = vi.spyOn(document, "addEventListener");
      const removeEventListenerSpy = vi.spyOn(document, "removeEventListener");

      const shortcuts: KeyboardShortcutConfig[] = [
        {
          key: "F2",
          action: mockAction,
        },
      ];

      const { unmount } = renderHook(() => useKeyboardShortcuts({ shortcuts }));

      expect(addEventListenerSpy).toHaveBeenCalledWith("keydown", expect.any(Function), { capture: true });

      unmount();

      expect(removeEventListenerSpy).toHaveBeenCalledWith("keydown", expect.any(Function), { capture: true });

      addEventListenerSpy.mockRestore();
      removeEventListenerSpy.mockRestore();
    });
  });
});
