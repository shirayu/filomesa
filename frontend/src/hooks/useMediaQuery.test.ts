import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getMediaQueryMatches, useMediaQuery } from "./useMediaQuery";

type MediaQueryListener = (event: Pick<MediaQueryListEvent, "matches">) => void;

const createMediaQueryList = (matches: boolean) => {
  const listeners: MediaQueryListener[] = [];
  const list = {
    matches,
    media: "(min-width: 768px)",
    onchange: null,
    addEventListener: vi.fn((_type: string, listener: MediaQueryListener) => {
      listeners.push(listener);
    }),
    removeEventListener: vi.fn((_type: string, listener: MediaQueryListener) => {
      const index = listeners.indexOf(listener);
      if (index !== -1) {
        listeners.splice(index, 1);
      }
    }),
    dispatchEvent: vi.fn(),
    dispatchChange: (nextMatches: boolean) => {
      // Like a real MediaQueryList, matches is updated before the change event fires.
      list.matches = nextMatches;
      for (const listener of listeners) {
        listener({ matches: nextMatches });
      }
    },
  };
  return list;
};

describe("useMediaQuery", () => {
  let mediaQuery: ReturnType<typeof createMediaQueryList>;

  beforeEach(() => {
    mediaQuery = createMediaQueryList(true);
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => mediaQuery),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses the current match on mount and subscribes to changes", () => {
    const { result } = renderHook(() => useMediaQuery("(min-width: 768px)"));

    expect(result.current).toBe(true);
    expect(window.matchMedia).toHaveBeenCalledWith("(min-width: 768px)");
    expect(mediaQuery.addEventListener).toHaveBeenCalledWith("change", expect.any(Function));

    act(() => {
      mediaQuery.dispatchChange(false);
    });

    expect(result.current).toBe(false);
  });

  it("notifies the optional change owner without firing on mount", () => {
    const onChange = vi.fn();
    renderHook(() => useMediaQuery("(min-width: 768px)", { onChange }));

    expect(onChange).not.toHaveBeenCalled();

    act(() => {
      mediaQuery.dispatchChange(false);
    });

    expect(onChange).toHaveBeenCalledWith(false);
  });

  it("removes the listener on unmount", () => {
    const { unmount } = renderHook(() => useMediaQuery("(min-width: 768px)"));

    unmount();

    expect(mediaQuery.removeEventListener).toHaveBeenCalledWith("change", expect.any(Function));
  });

  it("keeps the current match without subscribing when the event API is unavailable", () => {
    const unsupportedMediaQuery = {
      ...mediaQuery,
      addEventListener: undefined,
      removeEventListener: undefined,
    };
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => unsupportedMediaQuery),
    );

    const { result, unmount } = renderHook(() => useMediaQuery("(min-width: 768px)"));

    expect(result.current).toBe(true);
    expect(unsupportedMediaQuery.addEventListener).toBeUndefined();
    unmount();
    expect(unsupportedMediaQuery.removeEventListener).toBeUndefined();
  });

  it("returns the supplied fallback when matchMedia is unavailable", () => {
    vi.stubGlobal("matchMedia", undefined);

    expect(getMediaQueryMatches("(min-width: 768px)")).toBe(false);
    expect(getMediaQueryMatches("(min-width: 768px)", true)).toBe(true);
  });
});
