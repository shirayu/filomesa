import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestTranslator } from "@/test/utils/translation";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import { ChatHeaderModelSelector } from "./ChatHeaderModelSelector";
import type { ChatHeaderModelSelectorProps } from "./ChatHeaderModelSelector.types";

const setupMatchMedia = (matches: boolean) => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query) => ({
      matches,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
};

const modelStem = (id: string): string =>
  id
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+/, "model-");

const createModelResponse = (
  id: string,
  name: string | null,
  overrides: Partial<ModelResponse> = {},
): ModelResponse => {
  const stem = modelStem(id);
  return {
    id: trustedWireModelId(id),
    name,
    description: null,
    created: 1,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${stem}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${stem}`),
    ...overrides,
  };
};

const mockModels: ModelResponse[] = [
  createModelResponse("model-1", "Model 1"),
  createModelResponse("model-2", "Model 2"),
];

const defaultProps: ChatHeaderModelSelectorProps = {
  modelSelection: {
    sortedModels: mockModels,
    selectedModel: trustedWireModelId("model-1"),
    isLoadingModels: false,
    onSelectModel: vi.fn(),
    runningModels: new Set<WireModelId>(),
    lockedModels: new Set<WireModelId>(),
  },
  modelAnnotations: {
    getModelPreference: (_modelAnnotationKey: ModelAnnotationKey): ModelSetting | null => null,
    modelLabelDefinitions: [],
  },
  runtimeControls: {
    modelState: {
      isOn: true,
      isLocked: false,
      ownershipState: "unlocked",
      isLoading: false,
      providerFailureState: null,
    },
    onToggleModelPower: vi.fn(),
    onAcquireModelLease: vi.fn(),
    onReleaseCurrentTabModelLease: vi.fn(),
    onReleaseAllModelLeases: vi.fn().mockResolvedValue("released"),
    onRefreshModels: vi.fn(),
  },
  catalogStatus: {
    availability: "available",
    partialErrors: [],
    queryError: null,
    hasReceivedData: true,
    canConfigureProviders: false,
  },
  chrome: {
    mobilePanel: { isVisible: false, onShow: vi.fn() },
    slots: { modelMemoTrigger: null },
    t: createTestTranslator(),
  },
};

// Directional capability metadata remains part of capability filtering.
const visionModel = createModelResponse("qwen3-vl-32b/instruct:Q4_K_M", "Qwen3 VL", {
  capabilities: { image_input: "supported", image_output: "supported" },
});
const supportedModel = createModelResponse("gemma-4-31b/it:Q4_K_M", null, {
  capabilities: { image_input: "unknown", image_output: "unknown" },
});
const plainModel = createModelResponse("qwen3-30b/instruct:Q4_K_M", "Qwen3 30B", {
  capabilities: { image_input: "unsupported", image_output: "unsupported" },
});
const reasoningSupportedModel = createModelResponse("deepseek-r1", "DeepSeek R1", {
  capabilities: { image_input: "unknown", image_output: "unknown", reasoning: "supported" },
});

describe("ChatHeaderModelSelector - Controlled Component Integration", () => {
  beforeEach(() => {
    // Don't mock the Select component - use the real one to catch warnings
    vi.spyOn(console, "error").mockImplementation(() => {});
    setupMatchMedia(true);
  });

  it("keeps the model selector enabled when models are loaded without a saved default", () => {
    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{
          ...defaultProps.modelSelection,
          selectedModel: null,
        }}
      />,
    );

    for (const trigger of screen.getAllByTestId("model-select-trigger")) {
      expect(trigger).not.toBeDisabled();
    }
  });

  it("should handle real app initialization: models load with selection in single update", async () => {
    // Real app behavior: useModels calls selectDefaultModel immediately after models load
    // So sortedModels and selectedModel update together
    const { rerender } = render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{
          ...defaultProps.modelSelection,
          sortedModels: [],
          selectedModel: null,
          isLoadingModels: true,
        }}
      />,
    );

    // Simulate what happens in real app: models load AND default model selected simultaneously
    await act(async () => {
      rerender(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: mockModels,
            selectedModel: trustedWireModelId("model-1"),
            isLoadingModels: false,
          }}
        />,
      );
    });

    await waitFor(() => {
      const controlledWarnings = vi
        .mocked(console.error)
        .mock.calls.filter((call) =>
          call.some((arg) => typeof arg === "string" && arg.includes("changing from uncontrolled to controlled")),
        );

      if (controlledWarnings.length > 0) {
        console.error("Controlled/uncontrolled warnings detected:");
        for (const call of controlledWarnings) {
          console.error(call);
        }
      }

      expect(controlledWarnings).toHaveLength(0);
    });
  });

  describe("capability filter integration", () => {
    const filterModels = [visionModel, supportedModel, plainModel];

    it("shows all models when capability filter is 'all'", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{ ...defaultProps.modelSelection, sortedModels: filterModels, selectedModel: visionModel.id }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      await waitFor(() => {
        expect(screen.getAllByText(/qwen3-vl-32b/).length).toBeGreaterThan(0);
        expect(screen.getAllByText(/gemma-4-31b\/it/).length).toBeGreaterThan(0);
        expect(screen.getAllByText(/qwen3-30b\/instruct/).length).toBeGreaterThan(0);
      });
    });

    it("shows only supported image-input models", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{ ...defaultProps.modelSelection, sortedModels: filterModels, selectedModel: visionModel.id }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.filterOptions" }));
      fireEvent.click(await screen.findByRole("radio", { name: "chat.models.capability.image_input" }));

      await waitFor(() => {
        // Supported image-input model visible
        expect(screen.getAllByText(/qwen3-vl-32b/).length).toBeGreaterThan(0);
        // Unknown capability is not a positive match.
        expect(screen.queryAllByText(/gemma-4-31b\/it/).length).toBe(0);
        expect(screen.queryAllByText(/qwen3-30b\/instruct/).length).toBe(0);
      });
    });

    it("shows only supported image-output models", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{ ...defaultProps.modelSelection, sortedModels: filterModels, selectedModel: visionModel.id }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.filterOptions" }));
      fireEvent.click(await screen.findByRole("radio", { name: "chat.models.capability.image_output" }));

      await waitFor(() => {
        expect(screen.getAllByText(/qwen3-vl-32b/).length).toBeGreaterThan(0);
        expect(screen.queryAllByText(/gemma-4-31b\/it/).length).toBe(0);
        expect(screen.queryAllByText(/qwen3-30b\/instruct/).length).toBe(0);
      });
    });

    it("shows models with supported and enabled reasoning", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: [reasoningSupportedModel, plainModel],
            selectedModel: reasoningSupportedModel.id,
          }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.filterOptions" }));
      fireEvent.click(await screen.findByRole("radio", { name: "chat.models.reasoningEnabled" }));

      await waitFor(() => {
        expect(screen.getAllByText(/DeepSeek R1/).length).toBeGreaterThan(0);
        expect(screen.queryAllByText(/Qwen3 30B/).length).toBe(0);
      });
    });
  });

  describe("grouping integration", () => {
    const groupModels = [
      createModelResponse("gemma-4-12b:Q4_K_M", "Gemma 4 12B"),
      createModelResponse("gemma-4-31b/it:Q4_K_M", "Gemma 4 31B"),
      createModelResponse("qwen3-30b/instruct:Q4_K_M", "Qwen3 30B"),
    ];

    it("renders group headers when groupingMode is provider", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: groupModels,
            selectedModel: groupModels[0].id,
          }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.grouping" }));

      await waitFor(() => {
        const headerEls = document.querySelectorAll(".sticky.top-0");
        expect(headerEls.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("renders group headers when groupingMode is family", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: groupModels,
            selectedModel: groupModels[0].id,
          }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      const groupButton = await screen.findByRole("button", { name: "chat.models.grouping" });
      fireEvent.click(groupButton);
      fireEvent.click(groupButton);

      await waitFor(() => {
        const headerEls = document.querySelectorAll(".sticky.top-0");
        expect(headerEls.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("does not render group headers when groupingMode is none", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: groupModels,
            selectedModel: groupModels[0].id,
          }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      await waitFor(() => {
        // All models visible
        expect(screen.getAllByText(/Gemma 4 12B/).length).toBeGreaterThan(0);
        // No sticky group headers
        const headerEls = document.querySelectorAll(".sticky.top-0");
        expect(headerEls).toHaveLength(0);
      });
    });

    it("clicking Group button changes grouping and updates displayed headers", async () => {
      let toggle: (() => void) | undefined;
      render(
        <ChatHeaderModelSelector
          {...defaultProps}
          modelSelection={{
            ...defaultProps.modelSelection,
            sortedModels: groupModels,
            selectedModel: groupModels[0].id,
          }}
          chrome={{
            ...defaultProps.chrome,
            toggleRegistration: {
              onRegisterModelSelectToggle: (fn) => {
                toggle = fn;
              },
            },
          }}
        />,
      );

      act(() => {
        toggle?.();
      });

      await waitFor(() => {
        expect(document.querySelectorAll(".sticky.top-0")).toHaveLength(0);
      });

      const groupBtn = screen.getByRole("button", { name: "chat.models.grouping" });
      act(() => {
        fireEvent.click(groupBtn);
      });

      await waitFor(() => {
        const headerEls = document.querySelectorAll(".sticky.top-0");
        expect(headerEls.length).toBeGreaterThan(0);
      });
    });
  });
});
