import { act, renderHook } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatParams, ParameterDefinition } from "@/types/chat";
import { useParameterVisibility } from "./useParameterVisibility";

const mockParameterDefinitions: ParameterDefinition[] = [
  {
    key: "temperature",
    label: () => "Temperature",
    description: () => "Temperature description",
    type: "number",
    min: 0,
    max: 2,
    step: 0.1,
    defaultValue: 1,
  },
  {
    key: "max_completion_tokens",
    label: () => "Max Completion Tokens",
    description: () => "Max completion tokens description",
    type: "number",
    min: 1,
    max: 16000,
    step: 1,
  },
  {
    key: "top_p",
    label: () => "Top P",
    description: () => "Top P description",
    type: "number",
    min: 0,
    max: 1,
    step: 0.01,
    defaultValue: 1,
  },
];

const visibilityProps = (chatParams: ChatParams): { chatParams: ChatParams } => ({ chatParams });

describe("useParameterVisibility", () => {
  describe("initialization", () => {
    it("should initialize with no visible parameters when chatParams is empty", () => {
      const chatParams: ChatParams = {};
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.maxCompletionTokens).toBe(false);
      expect(result.current.visibleParams.topP).toBe(false);
    });

    it("should initialize with visible parameters when chatParams has values", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
        top_p: 0.9,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.visibleParams.maxCompletionTokens).toBe(false);
      expect(result.current.visibleParams.topP).toBe(true);
    });

    it("should handle max_completion_tokens visibility (includes max_tokens)", () => {
      const chatParams: ChatParams = {
        max_tokens: 1000,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.maxCompletionTokens).toBe(true);
    });

    it("should handle max_completion_tokens visibility when max_completion_tokens is set", () => {
      const chatParams: ChatParams = {
        max_completion_tokens: 2000,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.maxCompletionTokens).toBe(true);
    });

    it("should handle max_completion_tokens visibility when both max_tokens and max_completion_tokens are set", () => {
      const chatParams: ChatParams = {
        max_tokens: 1000,
        max_completion_tokens: 2000,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.maxCompletionTokens).toBe(true);
    });
  });

  describe("toggleParamVisibility", () => {
    it("should toggle parameter visibility from false to true", () => {
      const chatParams: ChatParams = {};
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(false);

      act(() => {
        result.current.toggleParamVisibility("temperature");
      });

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.paramToReset).toBe(null);
    });

    it("should toggle parameter visibility from true to false and set paramToReset", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(true);

      act(() => {
        result.current.toggleParamVisibility("temperature");
      });

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.paramToReset).toBe("temperature");
    });

    it("should toggle multiple parameters independently", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      act(() => {
        result.current.toggleParamVisibility("top_p");
      });

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.visibleParams.topP).toBe(true);
      expect(result.current.paramToReset).toBe(null);

      act(() => {
        result.current.toggleParamVisibility("temperature");
      });

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.topP).toBe(true);
      expect(result.current.paramToReset).toBe("temperature");
    });
  });

  describe("resetVisibility", () => {
    it("should reset all parameters to not visible", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
        top_p: 0.9,
        max_completion_tokens: 1000,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.visibleParams.topP).toBe(true);
      expect(result.current.visibleParams.maxCompletionTokens).toBe(true);

      act(() => {
        result.current.resetVisibility();
      });

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.topP).toBe(false);
      expect(result.current.visibleParams.maxCompletionTokens).toBe(false);
    });

    it("should reset all parameters when some are visible", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      act(() => {
        result.current.toggleParamVisibility("top_p");
      });

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.visibleParams.topP).toBe(true);

      act(() => {
        result.current.resetVisibility();
      });

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.topP).toBe(false);
    });
  });

  describe("paramToReset", () => {
    it("should be null initially", () => {
      const chatParams: ChatParams = {};
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.paramToReset).toBe(null);
    });

    it("should be set when toggling visibility to false", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      act(() => {
        result.current.toggleParamVisibility("temperature");
      });

      expect(result.current.paramToReset).toBe("temperature");
    });

    it("should be clearable via setParamToReset", () => {
      const chatParams: ChatParams = {
        temperature: 0.5,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      act(() => {
        result.current.toggleParamVisibility("temperature");
      });

      expect(result.current.paramToReset).toBe("temperature");

      act(() => {
        result.current.setParamToReset(null);
      });

      expect(result.current.paramToReset).toBe(null);
    });

    it("should be settable to a specific parameter via setParamToReset", () => {
      const chatParams: ChatParams = {};
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      act(() => {
        result.current.setParamToReset("top_p");
      });

      expect(result.current.paramToReset).toBe("top_p");
    });
  });

  describe("synchronization with chatParams", () => {
    it("should update visibility when chatParams changes", () => {
      const { result, rerender } = renderHook(
        ({ chatParams }) => useParameterVisibility(chatParams, mockParameterDefinitions),
        {
          initialProps: visibilityProps({}),
        },
      );

      expect(result.current.visibleParams.temperature).toBe(false);

      rerender(visibilityProps({ temperature: 0.5 }));

      expect(result.current.visibleParams.temperature).toBe(true);
    });

    it("should update visibility when chatParams values are removed", () => {
      const { result, rerender } = renderHook(
        ({ chatParams }) => useParameterVisibility(chatParams, mockParameterDefinitions),
        {
          initialProps: visibilityProps({ temperature: 0.5 }),
        },
      );

      expect(result.current.visibleParams.temperature).toBe(true);

      rerender(visibilityProps({}));

      expect(result.current.visibleParams.temperature).toBe(false);
    });

    it("should handle multiple parameter changes", () => {
      const { result, rerender } = renderHook(
        ({ chatParams }) => useParameterVisibility(chatParams, mockParameterDefinitions),
        {
          initialProps: visibilityProps({}),
        },
      );

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.topP).toBe(false);

      rerender(visibilityProps({ temperature: 0.5, top_p: 0.9 }));

      expect(result.current.visibleParams.temperature).toBe(true);
      expect(result.current.visibleParams.topP).toBe(true);

      rerender(visibilityProps({ top_p: 0.9 }));

      expect(result.current.visibleParams.temperature).toBe(false);
      expect(result.current.visibleParams.topP).toBe(true);
    });
  });

  describe("edge cases", () => {
    it("should handle empty parameterDefinitions", () => {
      const chatParams: ChatParams = { temperature: 0.5 };
      const { result } = renderHook(() => useParameterVisibility(chatParams, []));

      expect(result.current.visibleParams).toEqual({});
    });

    it("should handle null values in chatParams", () => {
      const chatParams: ChatParams = {
        temperature: createInvalidPayload<number>(null),
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(false);
    });

    it("should handle undefined values in chatParams", () => {
      const chatParams: ChatParams = {
        temperature: undefined,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(false);
    });

    it("should handle zero values in chatParams as visible", () => {
      const chatParams: ChatParams = {
        temperature: 0,
      };
      const { result } = renderHook(() => useParameterVisibility(chatParams, mockParameterDefinitions));

      expect(result.current.visibleParams.temperature).toBe(true);
    });

    it("does not re-render indefinitely when derived inputs are recreated with the same values", () => {
      let renderCount = 0;

      const { result } = renderHook(() => {
        renderCount++;
        const previous = useRef(renderCount);

        useParameterVisibility(
          { temperature: 0.5 },
          mockParameterDefinitions.map((definition) => ({ ...definition })),
        );

        previous.current = renderCount;
        return renderCount;
      });

      expect(result.current).toBeLessThan(5);
    });
  });
});
