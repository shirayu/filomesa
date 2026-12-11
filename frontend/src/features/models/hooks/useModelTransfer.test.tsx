import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { copyModelAnnotationApiModelsAnnotationsCopyPost } from "@/types/api/sdk.gen";
import { trustedModelAnnotationKey } from "@/types/semantic-types.gen";
import { useModelTransfer } from "./useModelTransfer";

vi.mock("@/lib/api-client", () => ({ apiClient: { name: "api-client" } }));
vi.mock("@/types/api/sdk.gen", () => ({
  copyModelAnnotationApiModelsAnnotationsCopyPost: vi.fn(),
}));

const copyModelAnnotationMock = vi.mocked(copyModelAnnotationApiModelsAnnotationsCopyPost);

describe("useModelTransfer", () => {
  beforeEach(() => {
    copyModelAnnotationMock.mockReset();
  });

  it("rethrows copy errors after recording them", async () => {
    const error = new Error("destination missing");
    copyModelAnnotationMock.mockRejectedValue(error);
    const { result } = renderHook(() => useModelTransfer());

    await act(async () => {
      await expect(
        result.current.copyAnnotations({
          source_canonical_model_key: trustedModelAnnotationKey("mk1:gpt-4o:aaaaaaaaaaaa"),
          target_canonical_model_keys: [trustedModelAnnotationKey("mk1:gpt-4o:bbbbbbbbbbbb")],
          source_kind: "active",
          fields: ["notes"],
          conflict_policy: "merge",
        }),
      ).rejects.toThrow(error);
    });

    expect(result.current.error).toBe(error);
    expect(result.current.isCopying).toBe(false);
  });
});
