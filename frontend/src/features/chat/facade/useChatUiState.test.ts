import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { VisibleMessageRange } from "@/features/chat/messages/display/MessageList/useVisibleMessageRange";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { useChatUiState } from "./useChatUiState";

const buildRange = (suffix: string): VisibleMessageRange => ({
  startMessageId: buildMessageId(`start-${suffix}`),
  endMessageId: buildMessageId(`end-${suffix}`),
  startCoverage: 1,
  endCoverage: 1,
});

describe("useChatUiState", () => {
  it("ignores visible-range updates while the branch navigator is closed", () => {
    const { result } = renderHook(() => useChatUiState());

    act(() => {
      result.current.onVisibleMessageRangeChange(buildRange("closed"));
    });

    expect(result.current.visibleMessageRange).toBeNull();
  });

  it("applies visible-range updates once the branch navigator opens", () => {
    const { result } = renderHook(() => useChatUiState());

    act(() => {
      result.current.onBranchNavigatorOpenChange(true);
      result.current.onVisibleMessageRangeChange(buildRange("open"));
    });

    expect(result.current.visibleMessageRange).toEqual(buildRange("open"));
  });

  it("clears the tracked visible range when the branch navigator closes", () => {
    const { result } = renderHook(() => useChatUiState());

    act(() => {
      result.current.onBranchNavigatorOpenChange(true);
      result.current.onVisibleMessageRangeChange(buildRange("open"));
    });
    expect(result.current.visibleMessageRange).not.toBeNull();

    act(() => {
      result.current.onBranchNavigatorOpenChange(false);
    });

    expect(result.current.visibleMessageRange).toBeNull();

    act(() => {
      result.current.onVisibleMessageRangeChange(buildRange("after-close"));
    });
    expect(result.current.visibleMessageRange).toBeNull();
  });
});
