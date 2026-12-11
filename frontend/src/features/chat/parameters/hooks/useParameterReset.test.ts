import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ChatParamKey, ParameterDefinition } from "@/types/chat";
import { useParameterReset } from "./useParameterReset";

const parameterDefinitions: ParameterDefinition[] = [
  {
    key: "logprobs",
    type: "boolean",
    label: () => "logprobs",
    description: () => "desc",
    resetKeys: ["top_logprobs"],
  },
  {
    key: "top_logprobs",
    type: "number",
    label: () => "top_logprobs",
    description: () => "desc",
  },
  {
    key: "max_completion_tokens",
    type: "number",
    label: () => "max_completion_tokens",
    description: () => "desc",
    resetKeys: ["max_tokens"],
  },
];

const createUpdateChatParamMock = () =>
  vi.fn<(key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void>();

describe("useParameterReset", () => {
  it("resets target parameter and resetKeys when paramToReset is provided", () => {
    const updateChatParam = createUpdateChatParamMock();
    const clearParamToReset = vi.fn();

    renderHook(() => useParameterReset("logprobs", parameterDefinitions, updateChatParam, clearParamToReset));

    expect(updateChatParam).toHaveBeenNthCalledWith(1, "logprobs", undefined);
    expect(updateChatParam).toHaveBeenNthCalledWith(2, "top_logprobs", undefined);
    expect(clearParamToReset).toHaveBeenCalledTimes(1);
  });

  it("skips effect for null paramToReset but reacts when value changes", () => {
    const updateChatParam = createUpdateChatParamMock();
    const clearParamToReset = vi.fn();

    const { rerender } = renderHook<ReturnType<typeof useParameterReset>, { paramToReset: ChatParamKey | null }>(
      ({ paramToReset }) => useParameterReset(paramToReset, parameterDefinitions, updateChatParam, clearParamToReset),
      { initialProps: { paramToReset: null } },
    );

    expect(updateChatParam).not.toHaveBeenCalled();

    rerender({ paramToReset: "max_completion_tokens" });

    expect(updateChatParam).toHaveBeenNthCalledWith(1, "max_completion_tokens", undefined);
    expect(updateChatParam).toHaveBeenNthCalledWith(2, "max_tokens", undefined);
    expect(clearParamToReset).toHaveBeenCalledTimes(1);
  });

  it("executeReset mirrors effect behavior", () => {
    const { result } = renderHook(() => useParameterReset(null, parameterDefinitions, vi.fn()));
    const updateParam = createUpdateChatParamMock();

    act(() => {
      result.current.executeReset("max_completion_tokens", parameterDefinitions, updateParam);
    });

    expect(updateParam).toHaveBeenNthCalledWith(1, "max_completion_tokens", undefined);
    expect(updateParam).toHaveBeenNthCalledWith(2, "max_tokens", undefined);

    act(() => {
      result.current.executeReset(null, parameterDefinitions, updateParam);
    });

    expect(updateParam).toHaveBeenCalledTimes(2);
  });

  it("resets multiple resetKeys and clears paramToReset once", () => {
    const updateChatParam = createUpdateChatParamMock();
    const clearParamToReset = vi.fn();

    const multiResetDefinitions: ParameterDefinition[] = [
      {
        key: "temperature",
        type: "number",
        label: () => "temperature",
        description: () => "desc",
        resetKeys: ["top_p", "presence_penalty"],
      },
      {
        key: "top_p",
        type: "number",
        label: () => "top_p",
        description: () => "desc",
      },
      {
        key: "presence_penalty",
        type: "number",
        label: () => "presence_penalty",
        description: () => "desc",
      },
    ];

    renderHook(() => useParameterReset("temperature", multiResetDefinitions, updateChatParam, clearParamToReset));

    expect(updateChatParam).toHaveBeenNthCalledWith(1, "temperature", undefined);
    expect(updateChatParam).toHaveBeenNthCalledWith(2, "top_p", undefined);
    expect(updateChatParam).toHaveBeenNthCalledWith(3, "presence_penalty", undefined);
    expect(clearParamToReset).toHaveBeenCalledTimes(1);
  });

  it("executeReset handles multiple resetKeys", () => {
    const { result } = renderHook(() => useParameterReset(null, parameterDefinitions, vi.fn()));
    const updateParam = createUpdateChatParamMock();

    const multiResetDefinitions: ParameterDefinition[] = [
      {
        key: "temperature",
        type: "number",
        label: () => "temperature",
        description: () => "desc",
        resetKeys: ["top_p", "presence_penalty"],
      },
      {
        key: "top_p",
        type: "number",
        label: () => "top_p",
        description: () => "desc",
      },
      {
        key: "presence_penalty",
        type: "number",
        label: () => "presence_penalty",
        description: () => "desc",
      },
    ];

    act(() => {
      result.current.executeReset("temperature", multiResetDefinitions, updateParam);
    });

    expect(updateParam).toHaveBeenNthCalledWith(1, "temperature", undefined);
    expect(updateParam).toHaveBeenNthCalledWith(2, "top_p", undefined);
    expect(updateParam).toHaveBeenNthCalledWith(3, "presence_penalty", undefined);
  });
});
