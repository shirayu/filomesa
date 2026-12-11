import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ModelCapabilities } from "@/types/api/types.gen";
import { useReasoningEffortSelection } from "./useReasoningEffortSelection";

const supportedCapabilities: ModelCapabilities = {
  image_input: "unknown",
  image_output: "unknown",
  audio_input: "unknown",
  audio_output: "unknown",
  reasoning: "supported",
};

type SelectionProps = {
  selectedModel: string | null;
  capabilities: ModelCapabilities | undefined;
};

describe("useReasoningEffortSelection", () => {
  it("keeps the selected override for later generations", () => {
    const { result } = renderHook(() => useReasoningEffortSelection("model-a", supportedCapabilities));

    act(() => result.current.setOverride("high"));
    expect(result.current.override).toBe("high");

    expect(result.current.override).toBe("high");
  });

  it("clears an override when model capability is lost", () => {
    const { result, rerender } = renderHook(
      ({ selectedModel, capabilities }: SelectionProps) => useReasoningEffortSelection(selectedModel, capabilities),
      { initialProps: { selectedModel: "model-a", capabilities: supportedCapabilities } satisfies SelectionProps },
    );

    act(() => result.current.setOverride("medium"));
    rerender({
      selectedModel: "model-a",
      capabilities: { ...supportedCapabilities, reasoning: "unsupported" },
    });

    expect(result.current.override).toBeNull();
    expect(result.current.disabledReason).toBe("unsupported");
  });

  it("keeps the selector disabled with a reason when no model is selected", () => {
    const { result } = renderHook(() => useReasoningEffortSelection(null, undefined));

    expect(result.current.isSupported).toBe(false);
    expect(result.current.disabledReason).toBe("model-unselected");
  });
});
