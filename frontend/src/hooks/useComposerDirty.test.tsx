import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { ComposerDirtyProvider, useComposerDirty } from "./useComposerDirty";

const wrapper = ({ children }: { children: ReactNode }) => <ComposerDirtyProvider>{children}</ComposerDirtyProvider>;

describe("useComposerDirty", () => {
  it("starts with clean state", () => {
    const { result } = renderHook(() => useComposerDirty(), { wrapper });
    expect(result.current.dirty).toEqual({ hasText: false, hasImages: false });
  });

  it("updates dirty state via setDirty", () => {
    const { result } = renderHook(() => useComposerDirty(), { wrapper });

    act(() => {
      result.current.setDirty({ hasText: true, hasImages: false });
    });

    expect(result.current.dirty).toEqual({ hasText: true, hasImages: false });
  });

  it("calls registered draft discard handler when discardDraft is called", () => {
    const { result } = renderHook(() => useComposerDirty(), { wrapper });
    const handler = vi.fn();

    act(() => {
      result.current.registerDraftDiscardHandler(handler);
    });
    act(() => {
      result.current.discardDraft();
    });

    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("unregisters handler when cleanup function is called", () => {
    const { result } = renderHook(() => useComposerDirty(), { wrapper });
    const handler = vi.fn();

    let unregister!: () => void;
    act(() => {
      unregister = result.current.registerDraftDiscardHandler(handler);
    });
    act(() => {
      unregister();
    });
    act(() => {
      result.current.discardDraft();
    });

    expect(handler).not.toHaveBeenCalled();
  });

  it("does not call previous handler after a new handler is registered", () => {
    const { result } = renderHook(() => useComposerDirty(), { wrapper });
    const first = vi.fn();
    const second = vi.fn();

    act(() => {
      result.current.registerDraftDiscardHandler(first);
    });
    act(() => {
      result.current.registerDraftDiscardHandler(second);
    });
    act(() => {
      result.current.discardDraft();
    });

    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("throws when used outside provider", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => renderHook(() => useComposerDirty())).toThrow(
      "useComposerDirty must be used within ComposerDirtyProvider",
    );
    consoleSpy.mockRestore();
  });
});
