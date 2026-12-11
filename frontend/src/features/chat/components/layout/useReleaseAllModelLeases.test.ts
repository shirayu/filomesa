import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useReleaseAllModelLeases } from "./useReleaseAllModelLeases";

const modelId = trustedWireModelId("test-model");

describe("useReleaseAllModelLeases", () => {
  it("keeps the dialog open and exposes conflict after a revision conflict", async () => {
    const releaseAllModelLeases = vi.fn().mockResolvedValue("conflict");
    const { result } = renderHook(() => useReleaseAllModelLeases(modelId, releaseAllModelLeases));

    act(() => result.current.request());
    await act(async () => result.current.confirm());

    expect(releaseAllModelLeases).toHaveBeenCalledOnce();
    expect(result.current.targetModelId).toBe(modelId);
    expect(result.current.conflict).toBe(true);
  });

  it("does not auto-retry a conflict", async () => {
    const releaseAllModelLeases = vi.fn().mockResolvedValue("conflict");
    const { result } = renderHook(() => useReleaseAllModelLeases(modelId, releaseAllModelLeases));

    act(() => result.current.request());
    await act(async () => result.current.confirm());

    expect(releaseAllModelLeases).toHaveBeenCalledOnce();
  });
});
