import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useMessageListEdgeNavigation } from "./useMessageListEdgeNavigation";

const setup = (totalCount: number) => {
  const scrollToIndex = vi.fn();
  const vListRef = { current: { scrollToIndex } };
  const calls: string[] = [];
  const onProgrammaticNavigationIntent = vi.fn(() => calls.push("intent"));
  const onNavigationCursorReset = vi.fn(() => calls.push("reset"));
  scrollToIndex.mockImplementation(() => calls.push("scroll"));
  const { result } = renderHook(() =>
    useMessageListEdgeNavigation({ totalCount, vListRef, onProgrammaticNavigationIntent, onNavigationCursorReset }),
  );
  return { result, scrollToIndex, onProgrammaticNavigationIntent, onNavigationCursorReset, calls, vListRef };
};

describe("useMessageListEdgeNavigation", () => {
  it("scrolls to the first row aligned to the start", () => {
    const { result, scrollToIndex, calls } = setup(5);

    result.current("first");

    expect(scrollToIndex).toHaveBeenCalledExactlyOnceWith(0, { align: "start" });
    expect(calls).toEqual(["intent", "scroll", "reset"]);
  });

  it("scrolls to the last row aligned to the end", () => {
    const { result, scrollToIndex, calls } = setup(5);

    result.current("last");

    expect(scrollToIndex).toHaveBeenCalledExactlyOnceWith(4, { align: "end" });
    expect(calls).toEqual(["intent", "scroll", "reset"]);
  });

  it("does nothing for an empty list", () => {
    const { result, scrollToIndex, onProgrammaticNavigationIntent, onNavigationCursorReset } = setup(0);

    result.current("first");
    result.current("last");

    expect(scrollToIndex).not.toHaveBeenCalled();
    expect(onProgrammaticNavigationIntent).not.toHaveBeenCalled();
    expect(onNavigationCursorReset).not.toHaveBeenCalled();
  });
});
