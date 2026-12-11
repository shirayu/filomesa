import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { render } from "@/test/utils/test-utils";
import { createTestTranslator } from "@/test/utils/translation";
import type { ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import { trustedByteSize, trustedProviderId } from "@/types/semantic-types.gen";
import { ProviderRuntimeStatusSummary } from "./ProviderRuntimeStatusSummary";

const t = createTestTranslator({
  "providers.runtimeStatus.vramUsage": "{{usedSize}} / {{totalSize}} ({{percent}})",
  "providers.runtimeStatus.sampledTime": "{{time}} ({{relativeTime}})",
  "providers.runtimeStatus.noGpuStats": "No GPU data",
  "providers.runtimeStatus.gpuWaitingForModel": "GPU monitoring is paused until a model is loaded",
  "providers.runtimeStatus.gpus": "GPUs",
});

const statusWithoutGpus = (waiting: boolean | undefined): ProviderRuntimeStatusResponse => ({
  provider_id: trustedProviderId("llama-swap"),
  supported: true,
  checked_at: "2026-07-11T01:59:00Z",
  performance: {
    sampled_at: "2026-07-11T00:00:00Z",
    gpus: [],
    ...(waiting === undefined ? {} : { gpu_monitoring_waiting_for_model: waiting }),
  },
});

describe("ProviderRuntimeStatusSummary", () => {
  it("uses the shared relative formatter for sampled runtime times", () => {
    const nowMs = Date.parse("2026-07-11T02:00:00Z");
    const status: ProviderRuntimeStatusResponse = {
      provider_id: trustedProviderId("llama-swap"),
      supported: true,
      checked_at: "2026-07-11T01:59:00Z",
      performance: {
        sampled_at: "2026-07-11T00:00:00Z",
        gpus: [
          {
            gpu_id: "pci:0000:01:00.0",
            name: "RTX 4090",
            vram_used_size_bytes: trustedByteSize(1_073_741_824),
            vram_total_size_bytes: trustedByteSize(25_769_803_776),
          },
        ],
      },
    };

    render(
      <ProviderRuntimeStatusSummary
        status={{ data: status, isLoading: false, error: null }}
        t={t}
        showSampleTime
        nowMs={nowMs}
      />,
    );

    expect(screen.getByText(/\(2 hours ago\)/)).toBeInTheDocument();
  });

  describe.each(["compact", "detail"] as const)("without GPU data (%s variant)", (variant) => {
    const renderStatus = (status: ProviderRuntimeStatusResponse) =>
      render(
        <ProviderRuntimeStatusSummary
          status={{ data: status, isLoading: false, error: null }}
          t={t}
          variant={variant}
        />,
      );

    it("explains the missing GPU data when GPU monitoring waits for a model", () => {
      renderStatus(statusWithoutGpus(true));

      expect(screen.getByText("GPU monitoring is paused until a model is loaded")).toBeInTheDocument();
      expect(screen.queryByText("No GPU data")).not.toBeInTheDocument();
    });

    it("keeps the plain message when GPU monitoring is not waiting", () => {
      renderStatus(statusWithoutGpus(false));

      expect(screen.getByText("No GPU data")).toBeInTheDocument();
      expect(screen.queryByText("GPU monitoring is paused until a model is loaded")).not.toBeInTheDocument();
    });

    it("keeps the plain message when the backend does not send the flag", () => {
      renderStatus(statusWithoutGpus(undefined));

      expect(screen.getByText("No GPU data")).toBeInTheDocument();
    });
  });

  it("does not show the waiting message next to GPUs that are reported", () => {
    const status = statusWithoutGpus(true);
    status.performance?.gpus.push({
      gpu_id: "pci:0000:01:00.0",
      name: "RTX 4090",
      vram_used_size_bytes: trustedByteSize(1_073_741_824),
      vram_total_size_bytes: trustedByteSize(25_769_803_776),
    });

    render(<ProviderRuntimeStatusSummary status={{ data: status, isLoading: false, error: null }} t={t} />);

    expect(screen.queryByText("GPU monitoring is paused until a model is loaded")).not.toBeInTheDocument();
  });
});
