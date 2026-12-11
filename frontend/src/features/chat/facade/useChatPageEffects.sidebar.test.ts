import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useResponsiveSidebarEffect } from "./useChatPageEffects.sidebar";

type ChangeListener = (event: Pick<MediaQueryListEvent, "matches">) => void;

const createMockMediaQuery = (matches: boolean) => {
  const listeners: ChangeListener[] = [];
  return {
    matches,
    addEventListener: vi.fn((_type: string, listener: ChangeListener) => {
      listeners.push(listener);
    }),
    removeEventListener: vi.fn((_type: string, listener: ChangeListener) => {
      const index = listeners.indexOf(listener);
      if (index !== -1) listeners.splice(index, 1);
    }),
    dispatchChange: (newMatches: boolean) => {
      for (const listener of listeners) {
        listener({ matches: newMatches });
      }
    },
    _listeners: listeners,
  };
};

describe("useResponsiveSidebarEffect", () => {
  let mockMatchMedia: ReturnType<typeof createMockMediaQuery>;

  beforeEach(() => {
    mockMatchMedia = createMockMediaQuery(true);
    vi.stubGlobal("window", {
      matchMedia: vi.fn(() => mockMatchMedia),
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("adds a change listener on mount", () => {
    const setIsParametersSidebarOpen = vi.fn();
    renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    expect(mockMatchMedia.addEventListener).toHaveBeenCalledWith("change", expect.any(Function));
  });

  it("does not call setIsParametersSidebarOpen when viewport widens to desktop, preserving the user's pin state", () => {
    const setIsParametersSidebarOpen = vi.fn();
    renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    act(() => {
      mockMatchMedia.dispatchChange(true);
    });

    expect(setIsParametersSidebarOpen).not.toHaveBeenCalled();
  });

  it("calls setIsParametersSidebarOpen with false when viewport narrows to mobile", () => {
    const setIsParametersSidebarOpen = vi.fn();
    renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    act(() => {
      mockMatchMedia.dispatchChange(false);
    });

    expect(setIsParametersSidebarOpen).toHaveBeenCalledWith(false);
  });

  it("removes the listener on unmount", () => {
    const setIsParametersSidebarOpen = vi.fn();
    const { unmount } = renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    unmount();

    expect(mockMatchMedia.removeEventListener).toHaveBeenCalledWith("change", expect.any(Function));
  });

  it("does not call setIsParametersSidebarOpen before a media query change event", () => {
    const setIsParametersSidebarOpen = vi.fn();
    renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    expect(setIsParametersSidebarOpen).not.toHaveBeenCalled();
  });

  it("keeps the panel unpinned after narrowing then widening back past the breakpoint", () => {
    const setIsParametersSidebarOpen = vi.fn();
    renderHook(() => useResponsiveSidebarEffect({ setIsParametersSidebarOpen }));

    act(() => {
      mockMatchMedia.dispatchChange(false);
      mockMatchMedia.dispatchChange(true);
    });

    expect(setIsParametersSidebarOpen).toHaveBeenCalledTimes(1);
    expect(setIsParametersSidebarOpen).toHaveBeenCalledWith(false);
  });
});
