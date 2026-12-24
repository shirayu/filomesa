import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import type { ChatParameterKey } from "@/types/api/types.gen";
import { useChatParameterPin } from "./useChatParameterPin";
import { useChatParameterPinning } from "./useChatParameterPinning";

vi.mock("./useChatParameterPin", () => ({
  useChatParameterPin: vi.fn(),
}));

const mockedUseChatParameterPin = vi.mocked(useChatParameterPin);

describe("useChatParameterPinning", () => {
  it("adds a key to the end of the saved order and persists it", async () => {
    const updatePinnedParameters = vi.fn().mockResolvedValue(undefined);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const onError = vi.fn();
    const { result } = renderHook(() => useChatParameterPinning(["temperature"], onError));

    await act(async () => {
      await result.current.togglePin("top_p");
    });

    expect(updatePinnedParameters).toHaveBeenCalledWith(["temperature", "top_p"], false);
    expect(onError).not.toHaveBeenCalled();
  });

  it("removes an already-pinned key on toggle", async () => {
    const updatePinnedParameters = vi.fn().mockResolvedValue(undefined);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const { result } = renderHook(() => useChatParameterPinning(["temperature", "top_p"], vi.fn()));

    await act(async () => {
      await result.current.togglePin("temperature");
    });

    expect(updatePinnedParameters).toHaveBeenCalledWith(["top_p"], false);
  });

  it("keeps displaying the saved snapshot and reports the error when the mutation fails", async () => {
    const failure = new Error("save failed");
    const updatePinnedParameters = vi.fn().mockRejectedValue(failure);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const onError = vi.fn();
    const savedOrder: readonly ChatParameterKey[] = ["temperature"];
    const { result } = renderHook(() => useChatParameterPinning(savedOrder, onError));

    await act(async () => {
      await result.current.togglePin("top_p");
    });

    expect(onError).toHaveBeenCalledWith(failure);
    expect(result.current.pinnedKeys).toBe(savedOrder);
    expect(result.current.isSaving).toBe(false);
  });

  it("builds consecutive toggles on the previous request while the saved snapshot is stale", async () => {
    const updatePinnedParameters = vi.fn().mockResolvedValue(undefined);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const { result } = renderHook(() => useChatParameterPinning(["temperature"], vi.fn(), false));

    await act(async () => {
      await Promise.all([result.current.toggleHistoryRangePin(), result.current.togglePin("top_p")]);
    });

    expect(updatePinnedParameters).toHaveBeenNthCalledWith(1, ["temperature"], true);
    expect(updatePinnedParameters).toHaveBeenNthCalledWith(2, ["temperature", "top_p"], true);
  });

  it("builds on the displayed snapshot while a newer snapshot is not committed", async () => {
    const updatePinnedParameters = vi.fn().mockResolvedValue(undefined);
    mockedUseChatParameterPin.mockReturnValue(updatePinnedParameters);
    const onError = vi.fn();
    const hook = renderDiscardableHook(
      (saved: readonly ChatParameterKey[]) => useChatParameterPinning(saved, onError),
      ["temperature"],
    );

    await hook.startSuspendedTransition(["seed"]);
    await act(async () => {
      await hook.result.current.togglePin("top_p");
    });

    expect(updatePinnedParameters).toHaveBeenCalledWith(["temperature", "top_p"], false);
  });
});
