import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useKeyboardShortcuts from "@/hooks/ui/keyboard/useKeyboardShortcuts";
import { useChatKeyboardShortcuts } from "./useChatKeyboardShortcuts";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

type VoidFn = () => void;

describe("useChatKeyboardShortcuts", () => {
  let mockFocusInput: VoidFn;
  let mockStopMessage: VoidFn;
  let mockToggleSendRole: VoidFn;
  let mockScrollToLatest: VoidFn;
  let mockToggleModelSelect: VoidFn;
  let mockJumpToPreviousMessage: VoidFn;
  let mockJumpToNextMessage: VoidFn;
  let mockOpenMessageNavigation: VoidFn;
  let mockOpenMessageSearch: VoidFn;

  beforeEach(() => {
    vi.spyOn(useKeyboardShortcuts, "useKeyboardShortcuts");
    mockFocusInput = vi.fn<VoidFn>();
    mockStopMessage = vi.fn<VoidFn>();
    mockToggleSendRole = vi.fn<VoidFn>();
    mockScrollToLatest = vi.fn<VoidFn>();
    mockToggleModelSelect = vi.fn<VoidFn>();
    mockJumpToPreviousMessage = vi.fn<VoidFn>();
    mockJumpToNextMessage = vi.fn<VoidFn>();
    mockOpenMessageNavigation = vi.fn<VoidFn>();
    mockOpenMessageSearch = vi.fn<VoidFn>();
  });

  describe("Hook initialization", () => {
    it("should return focusInput and stopMessage functions", () => {
      const { result } = renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
          openMessageSearch: mockOpenMessageSearch,
        }),
      );

      expect(result.current.focusInput).toBe(mockFocusInput);
      expect(result.current.stopMessage).toBe(mockStopMessage);
      expect(result.current.toggleSendRole).toBe(mockToggleSendRole);
      expect(result.current.scrollToLatest).toBe(mockScrollToLatest);
      expect(result.current.toggleModelSelect).toBe(mockToggleModelSelect);
      expect(result.current.jumpToPreviousMessage).toBe(mockJumpToPreviousMessage);
      expect(result.current.jumpToNextMessage).toBe(mockJumpToNextMessage);
      expect(result.current.openMessageNavigation).toBe(mockOpenMessageNavigation);
    });

    it("should call useKeyboardShortcuts with shortcuts", () => {
      renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
        }),
      );

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledWith({
        shortcuts: expect.any(Array),
        enabled: true,
      });
    });

    it("should call useKeyboardShortcuts with enabled false when disabled", () => {
      renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
          enabled: false,
        }),
      );

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledWith({
        shortcuts: expect.any(Array),
        enabled: false,
      });
    });
  });

  describe("Shortcut configuration", () => {
    it("should configure correct shortcuts", () => {
      renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
          openMessageSearch: mockOpenMessageSearch,
        }),
      );

      const callArgs = vi.mocked(useKeyboardShortcuts.useKeyboardShortcuts).mock.calls[0][0];
      const shortcuts = callArgs.shortcuts;

      expect(shortcuts).toHaveLength(16);

      // F2 shortcut
      const f2Shortcut = shortcuts.find((s) => s.key === "F2");
      expect(f2Shortcut).toBeDefined();
      expect(f2Shortcut?.action).toBe(mockFocusInput);
      expect(f2Shortcut?.description).toBe("chat.shortcuts.focusInput");

      // Ctrl+I shortcut
      const ctrlIShortcut = shortcuts.find((s) => s.key === "i" && s.ctrlKey === true);
      expect(ctrlIShortcut).toBeDefined();
      expect(ctrlIShortcut?.action).toBe(mockFocusInput);
      expect(ctrlIShortcut?.description).toBe("chat.shortcuts.focusInput");

      // Ctrl+Alt+S shortcut
      const toggleSendRoleShortcut = shortcuts.find((s) => s.key === "s" && s.ctrlKey === true && s.altKey === true);
      expect(toggleSendRoleShortcut).toBeDefined();
      expect(toggleSendRoleShortcut?.action).toBe(mockToggleSendRole);
      expect(toggleSendRoleShortcut?.description).toBe("chat.shortcuts.toggleSendRole");
      expect(toggleSendRoleShortcut?.allowInEditable).toBe(true);

      const ctrlDotShortcut = shortcuts.find((s) => s.key === "." && s.ctrlKey === true);
      expect(ctrlDotShortcut).toBeDefined();
      expect(ctrlDotShortcut?.action).toBe(mockToggleSendRole);
      expect(ctrlDotShortcut?.description).toBe("chat.shortcuts.toggleSendRole");
      expect(ctrlDotShortcut?.allowInEditable).toBe(true);

      const cmdDotShortcut = shortcuts.find((s) => s.key === "." && s.metaKey === true);
      expect(cmdDotShortcut).toBeDefined();
      expect(cmdDotShortcut?.action).toBe(mockToggleSendRole);
      expect(cmdDotShortcut?.description).toBe("chat.shortcuts.toggleSendRole");
      expect(cmdDotShortcut?.allowInEditable).toBe(true);

      // Ctrl/Cmd+Shift+ArrowDown shortcuts
      const ctrlArrowShortcut = shortcuts.find(
        (s) => s.key === "ArrowDown" && s.ctrlKey === true && s.shiftKey === true,
      );
      expect(ctrlArrowShortcut).toBeDefined();
      expect(ctrlArrowShortcut?.action).toBe(mockScrollToLatest);
      expect(ctrlArrowShortcut?.description).toBe("chat.shortcuts.scrollToLatest");
      expect(ctrlArrowShortcut?.allowInEditable).toBe(true);

      const cmdArrowShortcut = shortcuts.find(
        (s) => s.key === "ArrowDown" && s.metaKey === true && s.shiftKey === true,
      );
      expect(cmdArrowShortcut).toBeDefined();
      expect(cmdArrowShortcut?.action).toBe(mockScrollToLatest);
      expect(cmdArrowShortcut?.description).toBe("chat.shortcuts.scrollToLatest");
      expect(cmdArrowShortcut?.allowInEditable).toBe(true);

      // Ctrl/Cmd+ArrowUp shortcuts (jump to previous message)
      const ctrlArrowUpShortcut = shortcuts.find(
        (s) => s.key === "ArrowUp" && s.ctrlKey === true && s.shiftKey !== true,
      );
      expect(ctrlArrowUpShortcut).toBeDefined();
      expect(ctrlArrowUpShortcut?.action).toBe(mockJumpToPreviousMessage);
      expect(ctrlArrowUpShortcut?.description).toBe("chat.shortcuts.jumpToPreviousMessage");
      expect(ctrlArrowUpShortcut?.allowInEditable).toBe(true);

      const cmdArrowUpShortcut = shortcuts.find(
        (s) => s.key === "ArrowUp" && s.metaKey === true && s.shiftKey !== true,
      );
      expect(cmdArrowUpShortcut).toBeDefined();
      expect(cmdArrowUpShortcut?.action).toBe(mockJumpToPreviousMessage);
      expect(cmdArrowUpShortcut?.description).toBe("chat.shortcuts.jumpToPreviousMessage");
      expect(cmdArrowUpShortcut?.allowInEditable).toBe(true);

      // Ctrl/Cmd+ArrowDown shortcuts (jump to next message)
      const ctrlArrowDownShortcut = shortcuts.find(
        (s) => s.key === "ArrowDown" && s.ctrlKey === true && s.shiftKey !== true,
      );
      expect(ctrlArrowDownShortcut).toBeDefined();
      expect(ctrlArrowDownShortcut?.action).toBe(mockJumpToNextMessage);
      expect(ctrlArrowDownShortcut?.description).toBe("chat.shortcuts.jumpToNextMessage");
      expect(ctrlArrowDownShortcut?.allowInEditable).toBe(true);

      const cmdArrowDownShortcut = shortcuts.find(
        (s) => s.key === "ArrowDown" && s.metaKey === true && s.shiftKey !== true,
      );
      expect(cmdArrowDownShortcut).toBeDefined();
      expect(cmdArrowDownShortcut?.action).toBe(mockJumpToNextMessage);
      expect(cmdArrowDownShortcut?.description).toBe("chat.shortcuts.jumpToNextMessage");
      expect(cmdArrowDownShortcut?.allowInEditable).toBe(true);

      // Escape shortcut
      const escapeShortcut = shortcuts.find((s) => s.key === "Escape");
      expect(escapeShortcut).toBeDefined();
      expect(escapeShortcut?.action).toBe(mockStopMessage);
      expect(escapeShortcut?.description).toBe("chat.shortcuts.stopStreaming");

      // F4 shortcut
      const f4Shortcut = shortcuts.find((s) => s.key === "F4");
      expect(f4Shortcut).toBeDefined();
      expect(f4Shortcut?.action).toBe(mockToggleModelSelect);
      expect(f4Shortcut?.description).toBe("chat.shortcuts.toggleModelSelect");
      expect(f4Shortcut?.allowInEditable).toBe(true);

      const f8Shortcut = shortcuts.find((s) => s.key === "F8");
      expect(f8Shortcut).toBeDefined();
      expect(f8Shortcut?.action).toBe(mockOpenMessageNavigation);
      expect(f8Shortcut?.description).toBe("chat.shortcuts.openMessageNavigation");
      expect(f8Shortcut?.allowInEditable).toBe(true);

      const ctrlFShortcut = shortcuts.find((s) => s.key === "f" && s.ctrlKey === true);
      expect(ctrlFShortcut).toBeDefined();
      expect(ctrlFShortcut?.action).toBe(mockOpenMessageSearch);
      expect(ctrlFShortcut?.description).toBe("chat.shortcuts.openMessageSearch");
      expect(ctrlFShortcut?.allowInEditable).toBe(true);

      const cmdFShortcut = shortcuts.find((s) => s.key === "f" && s.metaKey === true);
      expect(cmdFShortcut).toBeDefined();
      expect(cmdFShortcut?.action).toBe(mockOpenMessageSearch);
      expect(cmdFShortcut?.description).toBe("chat.shortcuts.openMessageSearch");
      expect(cmdFShortcut?.allowInEditable).toBe(true);
    });

    it("should configure conditions correctly for not loading state", () => {
      renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
        }),
      );

      const callArgs = vi.mocked(useKeyboardShortcuts.useKeyboardShortcuts).mock.calls[0][0];
      const shortcuts = callArgs.shortcuts;

      const f2Shortcut = shortcuts.find((s) => s.key === "F2");
      const escapeShortcut = shortcuts.find((s) => s.key === "Escape");

      // F2 should work when not loading
      expect(f2Shortcut?.condition?.()).toBe(true);
      // Escape should not work when not loading
      expect(escapeShortcut?.condition?.()).toBe(false);
    });

    it("should configure conditions correctly for loading state", () => {
      renderHook(() =>
        useChatKeyboardShortcuts({
          isLoading: true,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
        }),
      );

      const callArgs = vi.mocked(useKeyboardShortcuts.useKeyboardShortcuts).mock.calls[0][0];
      const shortcuts = callArgs.shortcuts;

      const f2Shortcut = shortcuts.find((s) => s.key === "F2");
      const escapeShortcut = shortcuts.find((s) => s.key === "Escape");

      // F2 should not work when loading
      expect(f2Shortcut?.condition?.()).toBe(false);
      // Escape should work when loading
      expect(escapeShortcut?.condition?.()).toBe(true);
    });
  });

  describe("Dependencies update", () => {
    it("should update shortcuts when isLoading changes", () => {
      const { rerender } = renderHook((props) => useChatKeyboardShortcuts(props), {
        initialProps: {
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
        },
      });

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledTimes(1);

      // Change loading state
      rerender({
        isLoading: true,
        focusInput: mockFocusInput,
        stopMessage: mockStopMessage,
        toggleSendRole: mockToggleSendRole,
        scrollToLatest: mockScrollToLatest,
        toggleModelSelect: mockToggleModelSelect,
        jumpToPreviousMessage: mockJumpToPreviousMessage,
        jumpToNextMessage: mockJumpToNextMessage,
        openMessageNavigation: mockOpenMessageNavigation,
      });

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledTimes(2);
    });

    it("should update shortcuts when functions change", () => {
      const newMockFocusInput = vi.fn();
      const newMockStopMessage = vi.fn();
      const newMockToggleSendRole = vi.fn();
      const newMockScrollToLatest = vi.fn();
      const newMockToggleModelSelect = vi.fn();
      const newMockJumpToPreviousMessage = vi.fn();
      const newMockJumpToNextMessage = vi.fn();
      const newMockOpenMessageNavigation = vi.fn();

      const { rerender } = renderHook((props) => useChatKeyboardShortcuts(props), {
        initialProps: {
          isLoading: false,
          focusInput: mockFocusInput,
          stopMessage: mockStopMessage,
          toggleSendRole: mockToggleSendRole,
          scrollToLatest: mockScrollToLatest,
          toggleModelSelect: mockToggleModelSelect,
          jumpToPreviousMessage: mockJumpToPreviousMessage,
          jumpToNextMessage: mockJumpToNextMessage,
          openMessageNavigation: mockOpenMessageNavigation,
        },
      });

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledTimes(1);

      // Change functions
      rerender({
        isLoading: false,
        focusInput: newMockFocusInput,
        stopMessage: newMockStopMessage,
        toggleSendRole: newMockToggleSendRole,
        scrollToLatest: newMockScrollToLatest,
        toggleModelSelect: newMockToggleModelSelect,
        jumpToPreviousMessage: newMockJumpToPreviousMessage,
        jumpToNextMessage: newMockJumpToNextMessage,
        openMessageNavigation: newMockOpenMessageNavigation,
      });

      expect(useKeyboardShortcuts.useKeyboardShortcuts).toHaveBeenCalledTimes(2);

      const updatedCallArgs = vi.mocked(useKeyboardShortcuts.useKeyboardShortcuts).mock.calls[1][0];
      const f2Shortcut = updatedCallArgs.shortcuts.find((s) => s.key === "F2");
      expect(f2Shortcut?.action).toBe(newMockFocusInput);
      const ctrlArrowShortcut = updatedCallArgs.shortcuts.find(
        (s) => s.key === "ArrowDown" && s.ctrlKey === true && s.shiftKey === true,
      );
      expect(ctrlArrowShortcut?.action).toBe(newMockScrollToLatest);
      const ctrlDotShortcut = updatedCallArgs.shortcuts.find((s) => s.key === "." && s.ctrlKey === true);
      expect(ctrlDotShortcut?.action).toBe(newMockToggleSendRole);
      const ctrlArrowUpShortcut = updatedCallArgs.shortcuts.find(
        (s) => s.key === "ArrowUp" && s.ctrlKey === true && s.shiftKey !== true,
      );
      expect(ctrlArrowUpShortcut?.action).toBe(newMockJumpToPreviousMessage);
      const ctrlArrowDownShortcut = updatedCallArgs.shortcuts.find(
        (s) => s.key === "ArrowDown" && s.ctrlKey === true && s.shiftKey !== true,
      );
      expect(ctrlArrowDownShortcut?.action).toBe(newMockJumpToNextMessage);
      const f8Shortcut = updatedCallArgs.shortcuts.find((s) => s.key === "F8");
      expect(f8Shortcut?.action).toBe(newMockOpenMessageNavigation);
    });
  });
});
