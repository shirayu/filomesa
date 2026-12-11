import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useChatParams } from "./useChatParams";

describe("useChatParams", () => {
  it("initializes with empty chatParams and null prompt config", () => {
    const { result } = renderHook(() => useChatParams());

    expect(result.current.chatParams).toEqual({});
    expect(result.current.workingPromptConfig).toBeNull();
    expect(result.current.isDirty).toBe(false);
  });

  it("updateChatParam can add and update values", () => {
    const { result } = renderHook(() => useChatParams());

    act(() => {
      result.current.updateChatParam("temperature", 0.7);
    });

    expect(result.current.chatParams.temperature).toBe(0.7);
  });

  it("passing undefined removes the key", () => {
    const { result } = renderHook(() => useChatParams());

    act(() => {
      result.current.updateChatParam("temperature", 0.7);
      result.current.updateChatParam("temperature", undefined);
    });

    expect(result.current.chatParams.temperature).toBeUndefined();
  });

  it("resetChatParams clears all params", () => {
    const { result } = renderHook(() => useChatParams());

    act(() => {
      result.current.updateChatParam("temperature", 0.7);
      result.current.resetChatParams();
    });

    expect(result.current.chatParams).toEqual({});
  });
});
