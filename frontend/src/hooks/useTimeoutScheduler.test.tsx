import { act, renderHook } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useTimeoutScheduler } from "./useTimeoutScheduler";

describe("useTimeoutScheduler", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("runs the scheduled callback once after the delay", () => {
    const callback = vi.fn();
    const { result } = renderHook(() => useTimeoutScheduler());

    act(() => result.current.schedule(callback, 100));
    act(() => vi.advanceTimersByTime(99));
    expect(callback).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1));
    expect(callback).toHaveBeenCalledTimes(1);

    act(() => vi.advanceTimersByTime(1000));
    expect(callback).toHaveBeenCalledTimes(1);
  });

  it("replaces the pending callback when scheduled again", () => {
    const first = vi.fn();
    const second = vi.fn();
    const { result } = renderHook(() => useTimeoutScheduler());

    act(() => result.current.schedule(first, 100));
    act(() => vi.advanceTimersByTime(50));
    act(() => result.current.schedule(second, 100));
    act(() => vi.advanceTimersByTime(100));

    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("does not run a cancelled callback", () => {
    const callback = vi.fn();
    const { result } = renderHook(() => useTimeoutScheduler());

    act(() => result.current.schedule(callback, 100));
    act(() => result.current.cancel());
    act(() => vi.advanceTimersByTime(200));

    expect(callback).not.toHaveBeenCalled();
  });

  it("does not run a pending callback after unmount", () => {
    const callback = vi.fn();
    const { result, unmount } = renderHook(() => useTimeoutScheduler());

    act(() => result.current.schedule(callback, 100));
    unmount();
    vi.advanceTimersByTime(200);

    expect(callback).not.toHaveBeenCalled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("ignores schedule calls made after unmount", () => {
    const callback = vi.fn();
    const { result, unmount } = renderHook(() => useTimeoutScheduler());

    unmount();
    result.current.schedule(callback, 100);

    expect(vi.getTimerCount()).toBe(0);
    vi.advanceTimersByTime(200);
    expect(callback).not.toHaveBeenCalled();
  });

  it("still schedules after the StrictMode mount-cleanup-mount cycle", () => {
    const callback = vi.fn();
    const { result } = renderHook(() => useTimeoutScheduler(), { wrapper: StrictMode });

    act(() => result.current.schedule(callback, 100));
    act(() => vi.advanceTimersByTime(100));

    expect(callback).toHaveBeenCalledTimes(1);
  });

  it("keeps stable schedule and cancel identities across renders", () => {
    const { result, rerender } = renderHook(() => useTimeoutScheduler());
    const { schedule, cancel } = result.current;

    rerender();

    expect(result.current.schedule).toBe(schedule);
    expect(result.current.cancel).toBe(cancel);
  });
});
