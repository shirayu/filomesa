import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { render } from "@/test/utils/test-utils";
import type {
  LlamaSwapConfigReadbackResponse,
  ProviderResponse,
  ProviderRuntimeStatusResponse,
} from "@/types/api/types.gen";
import { trustedByteSize, trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { ProviderDetailsPage } from "./ProviderDetailsPage";

const mockUseParams = vi.hoisted(() => vi.fn());
const mockUseProviderStatus = vi.hoisted(() => vi.fn());
const mockUseProviders = vi.hoisted(() => vi.fn());
const mockUseLlamaSwapConfig = vi.hoisted(() => vi.fn());
const mockUseOptionalAuth = vi.hoisted(() => vi.fn());
const mockRefetch = vi.hoisted(() => vi.fn());

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useParams: () => mockUseParams(),
  };
});

vi.mock("@/hooks/api/useProviderStatus", () => ({
  useProviderStatus: (...args: unknown[]) => mockUseProviderStatus(...args),
}));

vi.mock("@/hooks/api/useProviders", () => ({
  useProviders: (...args: unknown[]) => mockUseProviders(...args),
}));

vi.mock("@/hooks/api/useLlamaSwapConfig", () => ({
  useLlamaSwapConfig: (...args: unknown[]) => mockUseLlamaSwapConfig(...args),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useOptionalAuth: () => mockUseOptionalAuth(),
}));

describe("ProviderDetailsPage", () => {
  const providerId = trustedProviderId("llama-swap");

  beforeEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    mockUseParams.mockReturnValue({ providerId: "llama-swap" });
    mockUseOptionalAuth.mockReturnValue({ user: null });
    mockUseProviders.mockReturnValue({ data: undefined });
    mockUseLlamaSwapConfig.mockReturnValue({
      data: undefined,
      error: null,
      isError: false,
      isFetching: false,
      isPending: false,
      refetch: mockRefetch,
    });
    mockUseProviderStatus.mockReturnValue({
      data: undefined,
      isLoading: false,
      isFetching: false,
      error: null,
      refetch: mockRefetch,
    });
  });

  it("does not enable status fetching when provider id is missing", () => {
    mockUseParams.mockReturnValue({});

    render(<ProviderDetailsPage />);

    expect(screen.getByText("Provider not found.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeDisabled();
    expect(mockUseProviderStatus).toHaveBeenLastCalledWith(null, {
      enabled: false,
      refetchIntervalMs: 15_000,
    });
  });

  it("provides a models return link for non-admin users", () => {
    render(<ProviderDetailsPage />);

    expect(screen.getByRole("link", { name: "Models" })).toHaveAttribute("href", ROUTES.MODELS_ROOT);
  });

  it("renders detailed runtime status for the routed provider", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-11T00:00:30Z"));
    const status: ProviderRuntimeStatusResponse = {
      provider_id: providerId,
      supported: true,
      checked_at: "2026-07-11T00:00:10Z",
      performance: {
        sampled_at: "2026-07-11T00:00:05Z",
        system: {
          cpu_utilization_percent_per_core: [10, 20, 30, 40],
          ram_total_size_bytes: trustedByteSize(2147483648),
          ram_used_size_bytes: trustedByteSize(1073741824),
          ram_free_size_bytes: trustedByteSize(1073741824),
          swap_total_size_bytes: trustedByteSize(1073741824),
          swap_used_size_bytes: trustedByteSize(0),
          load_average_1m: 1.2,
          load_average_5m: 1.5,
          load_average_15m: 1.8,
          network_io: [
            {
              name: "eth0",
              received_size_bytes: trustedByteSize(1048576),
              sent_size_bytes: trustedByteSize(2097152),
            },
          ],
        },
        gpus: [
          {
            gpu_id: "pci:0000:01:00.0",
            name: "RTX 4090",
            vram_used_size_bytes: trustedByteSize(1073741824),
            vram_total_size_bytes: trustedByteSize(25769803776),
          },
        ],
      },
    };
    mockUseProviderStatus.mockReturnValue({
      data: status,
      isLoading: false,
      isFetching: false,
      error: null,
      refetch: mockRefetch,
    });

    render(<ProviderDetailsPage />);

    expect(screen.getByTestId("page-scroll-container").firstElementChild).toHaveClass("max-w-7xl");
    expect(mockUseProviderStatus).toHaveBeenLastCalledWith(providerId, {
      enabled: true,
      refetchIntervalMs: 15_000,
    });
    expect(screen.getByText("llama-swap")).toBeInTheDocument();
    expect(screen.getByText("Runtime Resources")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Runtime Resources" })).toBeInTheDocument();
    expect(screen.getAllByText("Sampled")).toHaveLength(1);
    expect(screen.getByText(/\(20 seconds ago\)/)).toBeInTheDocument();
    expect(screen.getByText(/\(25 seconds ago\)/)).toBeInTheDocument();
    expect(screen.getByText("System")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "System" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "GPUs" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 4, name: "RTX 4090" })).toBeInTheDocument();
    expect(screen.getByText("Rx 1 MiB / Tx 2 MiB")).toBeInTheDocument();
    expect(screen.getByText("1 GiB / 24 GiB (4.2%)")).toBeInTheDocument();
  });

  it("applies auto-refresh changes and allows manual refresh", async () => {
    const user = userEvent.setup();

    render(<ProviderDetailsPage />);

    const statusSection = screen.getByRole("heading", { name: "Runtime Resources" }).closest("section");
    if (!(statusSection instanceof HTMLElement)) throw new Error("runtime resources section not found");
    expect(within(statusSection).getByRole("switch", { name: "Auto refresh" })).toBeInTheDocument();
    expect(within(statusSection).getByRole("button", { name: "Refresh" })).toBeInTheDocument();

    expect(mockUseProviderStatus).toHaveBeenLastCalledWith(providerId, {
      enabled: true,
      refetchIntervalMs: 15_000,
    });

    await user.click(screen.getByRole("switch", { name: "Auto refresh" }));
    expect(mockUseProviderStatus).toHaveBeenLastCalledWith(providerId, {
      enabled: true,
      refetchIntervalMs: false,
    });

    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(mockRefetch).toHaveBeenCalledTimes(1);
  });

  it("gates llama-swap readback to an admin llama-swap provider", () => {
    const provider: ProviderResponse = {
      id: providerId,
      name: "Llama Swap",
      provider_type: "llama_swap",
      base_url: "http://localhost:9090/v1",
      model_management_url: "http://localhost:9090",
      timeout_seconds: trustedDurationSeconds(30),
      is_active: true,
    };
    const readback: LlamaSwapConfigReadbackResponse = {
      status: "available",
      version: "v255",
      health_check_timeout: { state: "explicit", seconds: 500 },
      global_send_loading_state: { state: "explicit", value: false },
      models: { "model-a": { state: "explicit", value: false } },
      recommendation: {
        timeout: {
          status: "too_short",
          saved_stream_model_load_timeout_seconds: trustedDurationSeconds(90),
          recommended_stream_model_load_timeout_seconds: trustedDurationSeconds(120),
          upstream_health_timeout_seconds: trustedDurationSeconds(500),
          next_action: "increase_stream_model_load_timeout",
        },
        loading_state: {
          observed_global_send_loading_state: false,
          recommended_global_send_loading_state: true,
          status: "disabled",
          next_action: "enable_global_send_loading_state",
        },
      },
    };
    mockUseOptionalAuth.mockReturnValue({ user: { role: "admin" } });
    mockUseProviders.mockReturnValue({ data: { providers: [provider] } });
    mockUseLlamaSwapConfig.mockReturnValue({
      data: readback,
      error: null,
      isError: false,
      isFetching: false,
      isPending: false,
      refetch: mockRefetch,
    });

    render(<ProviderDetailsPage />);

    expect(mockUseProviders).toHaveBeenCalledWith(true, { enabled: true });
    expect(mockUseLlamaSwapConfig).toHaveBeenCalledWith(providerId, { enabled: true });
    expect(screen.getByText("Saved llama-swap configuration")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Saved llama-swap configuration" })).toBeInTheDocument();
    expect(screen.getAllByRole("table")).toHaveLength(3);
    expect(screen.getByText("v255")).toBeInTheDocument();
    expect(screen.getByText("Upstream health timeout")).toBeInTheDocument();
    expect(screen.getByText("Model overrides")).toBeInTheDocument();
    expect(screen.getByText("Model-load timeout")).toBeInTheDocument();
    expect(screen.getByText("Global loading state")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "healthCheckTimeout" })).toHaveAttribute(
      "href",
      "https://github.com/mostlygeek/llama-swap/blob/v278/docs/config.example.yaml#L19-L25",
    );
    expect(screen.getByRole("link", { name: "sendLoadingState" })).toHaveAttribute(
      "href",
      "https://github.com/mostlygeek/llama-swap/blob/v278/docs/config.example.yaml#L169-L178",
    );
    expect(screen.getByText("Saved: 90 seconds")).toBeInTheDocument();
    expect(screen.getByText("Recommended minimum: 120 seconds")).toBeInTheDocument();
    expect(screen.getAllByText("Recommended: Enabled")).toHaveLength(1);
    const timeoutRow = screen.getByText("Model-load timeout").closest("tr");
    if (!(timeoutRow instanceof HTMLElement)) throw new Error("model-load timeout row not found");
    expect(within(timeoutRow).getByText(/Next action/).textContent).toBe(
      "Next action: Increase the saved model-load timeout (stream_model_load_timeout_seconds, healthCheckTimeout)",
    );
    const loadingStateRow = screen.getByText("Global loading state").closest("tr");
    if (!(loadingStateRow instanceof HTMLElement)) throw new Error("global loading state row not found");
    expect(within(loadingStateRow).getByText(/Next action/).textContent).toBe(
      "Next action: Enable global loading state (sendLoadingState)",
    );
    expect(within(loadingStateRow).getAllByText("Observed: Disabled")).toHaveLength(1);
    expect(screen.queryByText("Aligned")).not.toBeInTheDocument();
  });

  it("does not enable or render readback for non-admin users", () => {
    render(<ProviderDetailsPage />);

    expect(mockUseProviders).toHaveBeenCalledWith(true, { enabled: false });
    expect(mockUseLlamaSwapConfig).toHaveBeenCalledWith(providerId, { enabled: false });
    expect(screen.queryByText("Saved llama-swap configuration")).not.toBeInTheDocument();
  });

  it("keeps an admin authorization error distinct from upstream unavailability", () => {
    mockUseOptionalAuth.mockReturnValue({ user: { role: "admin" } });
    mockUseProviders.mockReturnValue({
      data: {
        providers: [
          {
            id: providerId,
            name: "Llama Swap",
            provider_type: "llama_swap",
            base_url: "http://localhost:9090/v1",
            timeout_seconds: trustedDurationSeconds(30),
            is_active: true,
          },
        ],
      },
    });
    mockUseLlamaSwapConfig.mockReturnValue({
      data: undefined,
      error: { status: 403 },
      isError: true,
      isFetching: false,
      isPending: false,
      refetch: mockRefetch,
    });

    render(<ProviderDetailsPage />);

    expect(screen.getByText("You are not authorized to read the llama-swap snapshot.")).toBeInTheDocument();
    expect(
      screen.queryByText("The llama-swap snapshot is unavailable. Provider save and runtime status are unaffected."),
    ).not.toBeInTheDocument();
  });
});
