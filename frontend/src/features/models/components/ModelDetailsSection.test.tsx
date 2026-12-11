import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestTranslator } from "@/test/utils/translation";
import { trustedByteSize, trustedProviderId, trustedTokenCount } from "@/types/semantic-types.gen";
import type { ModelDetailInfo } from "@/utils/modelDetailInfo";
import { ModelDetailsSection } from "./ModelDetailsSection";

const t = createTestTranslator({
  "models.details.tokenUnit": "tokens",
  "providers.runtimeStatus.vramUsage": "{{usedSize}} / {{totalSize}} ({{percent}})",
  "providers.runtimeStatus.sampledTime": "{{time}} ({{relativeTime}})",
});
const mockUseProviderStatus = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useProviderStatus", () => ({
  useProviderStatus: (...args: unknown[]) => mockUseProviderStatus(...args),
}));

describe("ModelDetailsSection", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseProviderStatus.mockReturnValue({ data: undefined, isLoading: false, error: null });
  });

  it("shows name, provider, family, and size when model info is present", () => {
    const model: ModelDetailInfo = {
      providerNames: ["Ollama"],
      providerTypes: [],
      modelFamily: "gemma",
      estimatedVramBytes: trustedByteSize(28_000_000_000),
      fileSizeBytes: trustedByteSize(26_000_000_000),
      capabilities: undefined,
    };

    render(<ModelDetailsSection modelId="gemma-4-12b:Q4_K_M" modelName="Gemma 4 12B" model={model} t={t} />);

    expect(screen.getByText("models.details.modelInfo")).toBeInTheDocument();
    expect(screen.getByText("models.details.providerInfo")).toBeInTheDocument();
    expect(screen.getByText("Gemma 4 12B")).toBeInTheDocument();
    expect(screen.getByText("gemma-4-12b:Q4_K_M")).toBeInTheDocument();
    expect(screen.getByText("Ollama")).toBeInTheDocument();
    expect(screen.getByText("models.details.providerType")).toBeInTheDocument();
    expect(screen.getByText("gemma")).toBeInTheDocument();
    expect(screen.getByText("26.1 GiB")).toBeInTheDocument();
    expect(screen.getByText("24.2 GiB")).toBeInTheDocument();
  });

  it("shows the decision badge and System One notice only for decision-capable models", () => {
    const model: ModelDetailInfo = {
      providerNames: [],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: { decision_output: "supported" },
    };

    const { rerender } = render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.getByText("models.details.decisionOutputNotice")).toBeInTheDocument();

    rerender(
      <ModelDetailsSection
        modelId="model-id"
        modelName="model-id"
        model={{ ...model, capabilities: { decision_output: "unsupported" } }}
        t={t}
      />,
    );

    expect(screen.queryByText("models.details.decisionOutputNotice")).not.toBeInTheDocument();
  });

  it("integrates reasoning support and mode without conflating their values", () => {
    const model: ModelDetailInfo = {
      providerNames: [],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: { reasoning: "unsupported" },
    };

    const { rerender } = render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(
      screen.getByRole("img", {
        name: "models.details.reasoning: models.details.unsupported",
      }),
    ).toBeInTheDocument();

    rerender(
      <ModelDetailsSection
        modelId="model-id"
        modelName="model-id"
        model={{ ...model, capabilities: undefined }}
        t={t}
      />,
    );

    expect(
      screen.getByRole("img", {
        name: "models.details.reasoning: models.details.unknown",
      }),
    ).toBeInTheDocument();
  });

  it("joins multiple provider names", () => {
    const model: ModelDetailInfo = {
      providerNames: ["Ollama", "LM Studio"],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: undefined,
    };

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.getByText("Ollama, LM Studio")).toBeInTheDocument();
  });

  it("shows every detail row with placeholders when the model is null", () => {
    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={null} t={t} />);

    expect(screen.getByText("models.details.modelId")).toBeInTheDocument();
    expect(screen.getByText("models.details.family")).toBeInTheDocument();
    expect(screen.getByText("models.details.size")).toBeInTheDocument();
    expect(screen.getByText("models.details.contextWindow")).toBeInTheDocument();
    expect(screen.getByText("models.details.inputLimit")).toBeInTheDocument();
    expect(screen.getByText("models.details.providerInfo")).toBeInTheDocument();
    expect(screen.getByText("models.details.provider")).toBeInTheDocument();
    expect(screen.getByText("models.details.resources")).toBeInTheDocument();
  });

  it("never shows Owned By or Created", () => {
    const model: ModelDetailInfo = {
      providerNames: ["Ollama"],
      providerTypes: [],
      modelFamily: "gemma",
      estimatedVramBytes: trustedByteSize(1024),
      fileSizeBytes: null,
      capabilities: undefined,
    };

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.queryByText("models.details.ownedBy")).not.toBeInTheDocument();
    expect(screen.queryByText("models.details.created")).not.toBeInTheDocument();
  });

  it("shows compact capability indicators from model capabilities", () => {
    const model: ModelDetailInfo = {
      providerNames: [],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: {
        image_input: "supported",
        image_output: "unknown",
        audio_input: "unsupported",
        audio_output: "unknown",
        reasoning: "supported",
      },
    };

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.getByText("models.details.capabilities")).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "chat.models.capability.image_input: models.details.supported" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "chat.models.capability.audio_input: models.details.unsupported" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("?")).toHaveLength(2);
    expect(screen.getByText("-")).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: "models.details.reasoning: models.details.supported",
      }),
    ).toBeInTheDocument();
  });

  it("shows context and input limits with their provenance", () => {
    const model: ModelDetailInfo = {
      providerNames: [],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: undefined,
      contextWindowTokens: trustedTokenCount(32768),
      contextWindowSource: "provider_reported",
      inputLimitTokens: null,
      inputLimitSource: null,
    };

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.getByText("models.details.contextWindow")).toBeInTheDocument();
    expect(screen.getByText("32,768 tokens")).toBeInTheDocument();
    expect(screen.getByText("models.details.sources.providerReported")).toBeInTheDocument();
    expect(screen.getByText("models.details.inputLimit")).toBeInTheDocument();
    expect(screen.getAllByText("models.details.notProvided")).toHaveLength(2);
  });

  it("shows provider resources when provider runtime status is supported", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-11T02:00:00Z"));
    const providerId = trustedProviderId("llama-swap");
    const model: ModelDetailInfo = {
      providerId,
      providerNames: ["Llama Swap"],
      providerTypes: ["llama_swap"],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: undefined,
    };
    mockUseProviderStatus.mockReturnValue({
      data: {
        provider_id: providerId,
        supported: true,
        checked_at: "2026-07-11T00:00:00Z",
        performance: {
          sampled_at: "2026-07-11T00:00:00Z",
          gpus: [
            {
              gpu_id: "pci:0000:01:00.0",
              name: "RTX 4090",
              vram_used_size_bytes: trustedByteSize(1073741824),
              vram_total_size_bytes: trustedByteSize(25769803776),
            },
          ],
        },
      },
      isLoading: false,
      error: null,
    });

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(mockUseProviderStatus).toHaveBeenCalledWith(providerId, { enabled: true, refetchIntervalMs: false });
    expect(screen.getByText("models.details.providerInfo")).toBeInTheDocument();
    expect(screen.getByText("llama_swap")).toBeInTheDocument();
    expect(screen.getByText("models.details.resources")).toBeInTheDocument();
    expect(screen.getByText("1 GiB / 24 GiB (4.2%)")).toBeInTheDocument();
    expect(screen.getByText(/\(2 hours ago\)/)).toBeInTheDocument();
  });

  it("shows llama-swap metadata instructions from an unknown value", () => {
    const providerId = trustedProviderId("llama-swap");
    const model: ModelDetailInfo = {
      providerId,
      providerNames: ["Llama Swap"],
      providerTypes: ["llama_swap"],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: undefined,
    };

    render(<ModelDetailsSection modelId="model-id" modelName="model-name" model={model} t={t} />);

    fireEvent.click(screen.getAllByRole("button", { name: "models.details.metadataHelp.trigger" })[0]);

    expect(screen.getByText("models.details.metadataHelp.configExample")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "models.details.metadataHelp.documentation" })).toHaveAttribute(
      "href",
      "https://github.com/mostlygeek/llama-swap/blob/v278/docs/config.example.yaml#L683-L686",
    );
  });

  it("shows provider resources when runtime status is unsupported", () => {
    const providerId = trustedProviderId("unsupported-provider");
    const model: ModelDetailInfo = {
      providerId,
      providerNames: ["Unsupported Provider"],
      providerTypes: [],
      modelFamily: null,
      estimatedVramBytes: null,
      fileSizeBytes: null,
      capabilities: undefined,
    };
    mockUseProviderStatus.mockReturnValue({
      data: {
        provider_id: providerId,
        supported: false,
        checked_at: "2026-07-11T00:00:00Z",
        performance: null,
      },
      isLoading: false,
      error: null,
    });

    render(<ModelDetailsSection modelId="model-id" modelName="model-id" model={model} t={t} />);

    expect(screen.getByText("models.details.providerInfo")).toBeInTheDocument();
    expect(screen.getByText("models.details.resources")).toBeInTheDocument();
    expect(screen.getByText("providers.runtimeStatus.unsupported")).toBeInTheDocument();
  });
});
