import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useDraftDialogLifecycle } from "./useDraftDialogLifecycle";

describe("useDraftDialogLifecycle", () => {
  it("starts a new session when opened and when the session key changes", () => {
    const resetDraftFromSource = vi.fn();
    const resetTransientState = vi.fn();
    const { result, rerender } = renderHook(
      ({ open, sessionKey }) =>
        useDraftDialogLifecycle({
          open,
          sessionKey,
          resetDraftFromSource,
          resetTransientState,
          onOpenChange: vi.fn(),
        }),
      { initialProps: { open: false, sessionKey: "first" } },
    );

    expect(resetDraftFromSource).not.toHaveBeenCalled();
    rerender({ open: true, sessionKey: "first" });
    expect(resetDraftFromSource).toHaveBeenCalledOnce();
    expect(resetTransientState).toHaveBeenCalledOnce();
    const firstSessionVersion = result.current.sessionVersion;

    rerender({ open: true, sessionKey: "second" });
    expect(resetDraftFromSource).toHaveBeenCalledTimes(2);
    expect(resetTransientState).toHaveBeenCalledTimes(2);
    expect(result.current.sessionVersion).toBeGreaterThan(firstSessionVersion);
  });

  it("resets and invalidates the session before notifying the parent on close", () => {
    const resetDraftFromSource = vi.fn();
    const resetTransientState = vi.fn();
    const onOpenChange = vi.fn();
    const { result } = renderHook(() =>
      useDraftDialogLifecycle({
        open: true,
        sessionKey: "first",
        resetDraftFromSource,
        resetTransientState,
        onOpenChange,
      }),
    );

    const sessionVersion = result.current.sessionVersion;
    resetDraftFromSource.mockClear();
    resetTransientState.mockClear();

    act(() => {
      result.current.close();
    });

    expect(resetDraftFromSource).toHaveBeenCalledOnce();
    expect(resetTransientState).toHaveBeenCalledOnce();
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(result.current.isCurrentSession(sessionVersion)).toBe(false);
  });

  it("does not reset or notify when canClose rejects the close", () => {
    const resetDraftFromSource = vi.fn();
    const resetTransientState = vi.fn();
    const onOpenChange = vi.fn();
    const { result } = renderHook(() =>
      useDraftDialogLifecycle({
        open: true,
        sessionKey: "first",
        resetDraftFromSource,
        resetTransientState,
        onOpenChange,
        canClose: () => false,
      }),
    );

    resetDraftFromSource.mockClear();
    resetTransientState.mockClear();

    act(() => {
      result.current.close();
    });

    expect(resetDraftFromSource).not.toHaveBeenCalled();
    expect(resetTransientState).not.toHaveBeenCalled();
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});
