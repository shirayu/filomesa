import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TempChatResetProvider, useTempChatReset } from "@/hooks/useTempChatReset";
import { useTempChatWarning } from "./useTempChatWarning";

const wrapper = ({ children }: { children: ReactNode }) => <TempChatResetProvider>{children}</TempChatResetProvider>;

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useTempChatWarning", () => {
  it("does not add beforeunload listener when disabled", () => {
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");
    renderHook(() => useTempChatWarning(false), { wrapper });
    expect(addEventListenerSpy).not.toHaveBeenCalledWith("beforeunload", expect.any(Function));
  });

  it("adds beforeunload listener when enabled", () => {
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");
    renderHook(() => useTempChatWarning(true), { wrapper });
    expect(addEventListenerSpy).toHaveBeenCalledWith("beforeunload", expect.any(Function));
  });

  it("removes beforeunload listener on cleanup", () => {
    const removeEventListenerSpy = vi.spyOn(window, "removeEventListener");
    const { unmount } = renderHook(() => useTempChatWarning(true), { wrapper });
    unmount();
    expect(removeEventListenerSpy).toHaveBeenCalledWith("beforeunload", expect.any(Function));
  });

  it("calls event.preventDefault when no reset has run", () => {
    renderHook(() => useTempChatWarning(true), { wrapper });

    const event = new Event("beforeunload");
    const preventDefaultSpy = vi.spyOn(event, "preventDefault");
    Object.defineProperty(event, "returnValue", { writable: true, value: undefined });

    act(() => {
      window.dispatchEvent(event);
    });

    expect(preventDefaultSpy).toHaveBeenCalled();
  });

  it("does not call event.preventDefault right after a reset", () => {
    const { result } = renderHook(
      () => {
        useTempChatWarning(true);
        return useTempChatReset();
      },
      { wrapper },
    );

    act(() => {
      result.current.triggerReset();
    });

    const event = new Event("beforeunload");
    const preventDefaultSpy = vi.spyOn(event, "preventDefault");

    act(() => {
      window.dispatchEvent(event);
    });

    expect(preventDefaultSpy).not.toHaveBeenCalled();
  });

  it("re-registers listener when enabled changes from false to true", () => {
    const addEventListenerSpy = vi.spyOn(window, "addEventListener");
    const { rerender } = renderHook(({ enabled }: { enabled: boolean }) => useTempChatWarning(enabled), {
      wrapper,
      initialProps: { enabled: false },
    });

    expect(addEventListenerSpy).not.toHaveBeenCalledWith("beforeunload", expect.any(Function));

    rerender({ enabled: true });

    expect(addEventListenerSpy).toHaveBeenCalledWith("beforeunload", expect.any(Function));
  });

  it("removes listener when enabled changes from true to false", () => {
    const removeEventListenerSpy = vi.spyOn(window, "removeEventListener");
    const { rerender } = renderHook(({ enabled }: { enabled: boolean }) => useTempChatWarning(enabled), {
      wrapper,
      initialProps: { enabled: true },
    });

    rerender({ enabled: false });

    expect(removeEventListenerSpy).toHaveBeenCalledWith("beforeunload", expect.any(Function));
  });

  it("blocks unload again after the guard re-enables following a reset", () => {
    const { result, rerender } = renderHook(
      ({ enabled }: { enabled: boolean }) => {
        useTempChatWarning(enabled);
        return useTempChatReset();
      },
      { wrapper, initialProps: { enabled: true } },
    );

    act(() => {
      result.current.triggerReset();
    });
    rerender({ enabled: false }); // reset cleared all local messages -> guard disabled
    rerender({ enabled: true }); // user typed a new message -> guard re-enabled

    const event = new Event("beforeunload");
    const preventDefaultSpy = vi.spyOn(event, "preventDefault");

    act(() => {
      window.dispatchEvent(event);
    });

    expect(preventDefaultSpy).toHaveBeenCalled();
  });
});
