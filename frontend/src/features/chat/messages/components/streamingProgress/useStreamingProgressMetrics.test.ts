import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useStreamingProgressMetrics } from "./useStreamingProgressMetrics";

describe("useStreamingProgressMetrics", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00.000Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("aggregates start/update/complete flow and resets after streaming ends", () => {
    const { result, rerender } = renderHook(
      ({ content, reasoningText, isStreaming }) =>
        useStreamingProgressMetrics({
          content,
          reasoningText,
          isStreaming,
        }),
      {
        initialProps: {
          content: "",
          reasoningText: "",
          isStreaming: false,
        },
      },
    );

    rerender({ content: "", reasoningText: "thinking...", isStreaming: true });
    expect(result.current.ttftMs).toBe(0);
    expect(result.current.hasFirstToken).toBe(true);
    expect(result.current.reasoningElapsedMs).toBe(0);
    expect(result.current.isReasoningCompleted).toBe(false);
    expect(result.current.isVisible).toBe(false);

    act(() => {
      vi.advanceTimersByTime(750);
    });
    expect(result.current.isVisible).toBe(true);
    expect(result.current.phaseElapsedMs).toBeGreaterThanOrEqual(500);

    rerender({ content: "final answer", reasoningText: "thinking...", isStreaming: true });
    act(() => {
      vi.advanceTimersByTime(250);
    });
    expect(result.current.isReasoningCompleted).toBe(true);
    expect(result.current.reasoningElapsedMs).toBeGreaterThanOrEqual(0);
    expect(Number(result.current.formattedSpeed)).toBeGreaterThanOrEqual(0);

    rerender({ content: "final answer", reasoningText: "thinking...", isStreaming: false });
    expect(result.current.ttftMs).toBeNull();
    expect(result.current.reasoningElapsedMs).toBeNull();
    expect(result.current.phaseElapsedMs).toBe(0);
    expect(result.current.formattedSpeed).toBe("0.0");
    expect(result.current.isVisible).toBe(false);
    expect(result.current.hasFirstToken).toBe(false);
    expect(result.current.isReasoningCompleted).toBe(false);
  });

  it("keeps waiting state when token start event is missing", () => {
    const { result, rerender } = renderHook(
      ({ content, reasoningText, isStreaming }) =>
        useStreamingProgressMetrics({
          content,
          reasoningText,
          isStreaming,
        }),
      {
        initialProps: {
          content: "",
          reasoningText: "",
          isStreaming: false,
        },
      },
    );

    rerender({ content: "", reasoningText: "", isStreaming: true });
    act(() => {
      vi.advanceTimersByTime(1000);
    });

    expect(result.current.ttftMs).toBeNull();
    expect(result.current.hasFirstToken).toBe(false);
    expect(result.current.formattedSpeed).toBe("0.0");
    expect(result.current.phaseElapsedMs).toBeGreaterThanOrEqual(1000);
    expect(result.current.reasoningElapsedMs).toBeNull();
    expect(result.current.isReasoningCompleted).toBe(false);
  });

  it("calculates streaming speed from content and reasoning chunk updates", () => {
    const { result, rerender } = renderHook(
      ({ content, reasoningText, isStreaming }) =>
        useStreamingProgressMetrics({
          content,
          reasoningText,
          isStreaming,
        }),
      {
        initialProps: {
          content: "",
          reasoningText: "",
          isStreaming: false,
        },
      },
    );

    rerender({ content: "", reasoningText: "r".repeat(100), isStreaming: true });
    act(() => {
      vi.advanceTimersByTime(250);
    });

    rerender({ content: "c".repeat(100), reasoningText: "r".repeat(200), isStreaming: true });
    act(() => {
      vi.advanceTimersByTime(250);
    });

    expect(result.current.formattedSpeed).toBe("8.0");
  });

  it("handles out-of-order reasoning arrival after content already started", () => {
    const { result, rerender } = renderHook(
      ({ content, reasoningText, isStreaming }) =>
        useStreamingProgressMetrics({
          content,
          reasoningText,
          isStreaming,
        }),
      {
        initialProps: {
          content: "",
          reasoningText: "",
          isStreaming: false,
        },
      },
    );

    rerender({ content: "already emitted answer", reasoningText: "", isStreaming: true });
    expect(result.current.reasoningElapsedMs).toBeNull();
    expect(result.current.isReasoningCompleted).toBe(false);

    rerender({ content: "already emitted answer", reasoningText: "late chain-of-thought", isStreaming: true });
    act(() => {
      vi.advanceTimersByTime(250);
    });

    expect(result.current.reasoningElapsedMs).toBe(0);
    expect(result.current.isReasoningCompleted).toBe(true);
  });
});
