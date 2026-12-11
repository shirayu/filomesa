import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { PROVIDER_DEFAULTS } from "@/types/api/contracts.gen";
import { testProviderDraftModelApiAdminProvidersTestsPost } from "@/types/api/sdk.gen";
import type {
  ProviderDraftModelTestResponse,
  ProviderDraftModelTestSuccessResponse,
  ProviderResponse,
} from "@/types/api/types.gen";
import { trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { EditProviderDialog } from "./EditProviderDialog";

const mutate = vi.hoisted(() => vi.fn());
const handleError = vi.hoisted(() => vi.fn());
const handleSuccess = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useProviders", () => ({
  useUpdateProvider: () => ({ mutate, isPending: false }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError,
    handleSuccess,
    extractErrorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
  }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  testProviderDraftModelApiAdminProvidersTestsPost: vi.fn(),
}));

const provider: ProviderResponse = {
  id: trustedProviderId("local"),
  name: "Local",
  provider_type: "openai_compatible",
  base_url: "http://localhost:11434/v1",
  timeout_seconds: trustedDurationSeconds(30),
  stream_first_token_timeout_seconds: trustedDurationSeconds(60),
  stream_inter_chunk_timeout_seconds: trustedDurationSeconds(15),
  model_management_url: null,
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const llamaSwapProvider: ProviderResponse = {
  ...provider,
  id: trustedProviderId("llama-swap"),
  name: "Llama Swap",
  provider_type: "llama_swap",
  base_url: "http://localhost:9090/v1",
  model_management_url: "http://localhost:9090",
  stream_model_load_timeout_seconds: trustedDurationSeconds(90),
};

const response = (
  overrides: Partial<ProviderDraftModelTestSuccessResponse> = {},
): ProviderDraftModelTestSuccessResponse => ({
  models: [],
  warnings: [],
  model_test_status: "success",
  model_test_error_code: null,
  llama_swap_compatibility: null,
  ...overrides,
});

describe("EditProviderDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
      data: response(),
      error: undefined,
    });
    mutate.mockImplementation((_payload, options) => options?.onSuccess?.(provider));
  });

  it("shows the provider ID as a non-editable input with immutable guidance", () => {
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    const providerIdInput = screen.getByLabelText("Provider ID");
    expect(providerIdInput).toHaveValue(trustedProviderId("local"));
    expect(providerIdInput).toHaveAttribute("readonly");
    expect(screen.getByText("Provider ID", { selector: "label" })).toHaveClass("font-semibold");
    expect(screen.getByText("Provider ID cannot be changed after creation.")).toHaveClass("text-destructive");
    expect(screen.getByRole("heading", { level: 3, name: "Provider configuration" })).toHaveClass("bg-violet-50");
  });

  it("uses compact modal density without changing the update payload", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    expect(screen.getByLabelText(/Display Name/).parentElement).toHaveClass("space-y-1.5");
    await user.clear(screen.getByLabelText(/Display Name/));
    await user.type(screen.getByLabelText(/Display Name/), "Updated Local");
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith(
        { id: trustedProviderId("local"), name: "Updated Local" },
        expect.any(Object),
      );
    });
  });

  it("submits changed fields and reports the saved provider", async () => {
    const user = userEvent.setup();
    const onSuccess = vi.fn();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={onSuccess} />);

    await user.clear(screen.getByLabelText(/Display Name/));
    await user.type(screen.getByLabelText(/Display Name/), "Updated Local");
    await user.type(screen.getByLabelText(/API Key/), "secret");
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith(
        { id: trustedProviderId("local"), name: "Updated Local", api_key: "secret" },
        expect.any(Object),
      );
    });
    expect(onSuccess).toHaveBeenCalledWith(provider);
  });

  it("shows validation errors and blocks updates for out-of-range name and request timeout", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    await user.clear(screen.getByLabelText(/Display Name/));
    await user.click(screen.getByRole("button", { name: "Update Provider" }));
    expect(await screen.findByText("Display name is required")).toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();

    const nameInput = screen.getByLabelText(/Display Name/);
    fireEvent.change(nameInput, { target: { value: "A".repeat(129) } });
    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), { target: { value: "601" } });
    await user.click(screen.getByRole("button", { name: "Update Provider" }));
    expect(await screen.findAllByRole("alert")).toHaveLength(2);
    expect(mutate).not.toHaveBeenCalled();
  });

  it("starts a fresh draft when the same provider is reopened", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const { rerender } = render(
      <EditProviderDialog open onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />,
    );

    await user.clear(screen.getByLabelText(/Display Name/));
    await user.type(screen.getByLabelText(/Display Name/), "Unsaved name");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    rerender(<EditProviderDialog open={false} onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />);
    rerender(<EditProviderDialog open onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />);

    expect(screen.getByLabelText(/Display Name/)).toHaveValue("Local");
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("keeps saved llama-swap readback out of the edit dialog", () => {
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

    expect(screen.queryByText("Llama-swap cold start")).not.toBeInTheDocument();
    expect(screen.queryByText("Saved llama-swap configuration")).not.toBeInTheDocument();
    expect(screen.queryByText("500 seconds")).not.toBeInTheDocument();
    expect(screen.queryByText("Model overrides: 1")).not.toBeInTheDocument();
  });

  it("shows and submits the changed llama-swap model load timeout", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

    const timeoutInput = screen.getByLabelText("Model load timeout (seconds)");
    expect(timeoutInput).toHaveValue(90);
    fireEvent.change(timeoutInput, { target: { value: "180" } });
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith(
        { id: trustedProviderId("llama-swap"), stream_model_load_timeout_seconds: 180 },
        expect.any(Object),
      );
    });
  });

  it("shows saved streaming timeouts and sends only changed timeout fields", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    const firstTokenTimeout = screen.getByLabelText("First token timeout (seconds)");
    const chunkTimeout = screen.getByLabelText("Chunk interval timeout (seconds)");
    expect(firstTokenTimeout).toHaveValue(60);
    expect(chunkTimeout).toHaveValue(15);
    fireEvent.change(firstTokenTimeout, { target: { value: "45" } });
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith(
        { id: trustedProviderId("local"), stream_first_token_timeout_seconds: 45 },
        expect.any(Object),
      );
    });
    expect(screen.getByText(/Changes apply to new requests after saving/)).toBeInTheDocument();
  });

  it("blocks an inter-chunk timeout greater than the request timeout", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), { target: { value: "10" } });
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    expect(await screen.findByText("Chunk timeout must not exceed request timeout")).toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });

  it("sends the current edit draft to the generated model-test endpoint", async () => {
    const user = userEvent.setup();
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

    await user.clear(screen.getByLabelText("Base URL*"));
    await user.type(screen.getByLabelText("Base URL*"), "https://draft.example/v1");
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

    await waitFor(() => {
      expect(testProviderDraftModelApiAdminProvidersTestsPost).toHaveBeenCalledWith({
        client: expect.anything(),
        body: {
          provider_type: "llama_swap",
          base_url: "https://draft.example/v1",
          timeout_seconds: trustedDurationSeconds(30),
          model_management_url: "http://localhost:9090",
          stream_model_load_timeout_seconds: trustedDurationSeconds(90),
          provider_id: trustedProviderId("llama-swap"),
        },
      });
    });
  });

  it("renders partial, empty, and successful draft-test results", async () => {
    const user = userEvent.setup();
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost)
      .mockResolvedValueOnce({
        data: response({ models: [{ id: "model-a" }], warnings: ["model_entry_skipped"] }),
        error: undefined,
      })
      .mockResolvedValueOnce({ data: response(), error: undefined })
      .mockResolvedValueOnce({ data: response({ models: [{ id: "model-b" }] }), error: undefined });
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("Retrieved 1 models with 1 skipped entries.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("No models returned for this draft.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("Retrieved 1 models.")).toBeInTheDocument();
  });

  it("retries failed draft tests and reports safe errors", async () => {
    const user = userEvent.setup();
    const thrown = new Error("network down");
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockRejectedValue(thrown);
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("network down")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry connection test" })).toBeInTheDocument();
    expect(handleError).toHaveBeenCalledWith(thrown, "Failed to retrieve models.");
  });

  it("ignores a model-test completion from a closed session", async () => {
    const user = userEvent.setup();
    let resolveFirstRequest: (value: { data: ProviderDraftModelTestResponse; error?: undefined }) => void = () => {};
    const firstRequest = new Promise<{ data: ProviderDraftModelTestResponse; error?: undefined }>((resolve) => {
      resolveFirstRequest = resolve;
    });
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockReturnValueOnce(firstRequest);
    const onOpenChange = vi.fn();
    const { rerender } = render(
      <EditProviderDialog open onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />,
    );

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    rerender(<EditProviderDialog open={false} onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />);
    rerender(<EditProviderDialog open onOpenChange={onOpenChange} provider={provider} onSuccess={vi.fn()} />);
    resolveFirstRequest({ data: response({ models: [{ id: "stale-model" }] }) });

    await waitFor(() => expect(testProviderDraftModelApiAdminProvidersTestsPost).toHaveBeenCalledOnce());
    expect(screen.queryByText("stale-model")).not.toBeInTheDocument();
    expect(handleSuccess).not.toHaveBeenCalled();
    expect(handleError).not.toHaveBeenCalled();
  });

  it("uses the generated default when the saved llama-swap timeout is absent", async () => {
    const user = userEvent.setup();
    const providerWithoutTimeout = { ...llamaSwapProvider, stream_model_load_timeout_seconds: undefined };
    render(<EditProviderDialog open onOpenChange={vi.fn()} provider={providerWithoutTimeout} onSuccess={vi.fn()} />);

    expect(screen.getByLabelText("Model load timeout (seconds)")).toHaveValue(
      Number(PROVIDER_DEFAULTS.stream_model_load_timeout_seconds),
    );
    await user.click(screen.getByRole("button", { name: "Update Provider" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith({ id: trustedProviderId("llama-swap") }, expect.any(Object));
    });
  });

  describe("llama-swap compatibility", () => {
    const compat = (
      overrides: Partial<NonNullable<ProviderDraftModelTestSuccessResponse["llama_swap_compatibility"]>>,
    ) => ({
      actual_version: "v100",
      eligibility: "supported" as const,
      minimum_supported_version: "v999",
      reason: null,
      ...overrides,
    });

    it("shows the response minimum and keeps unsupported visible after a model-list success", async () => {
      const user = userEvent.setup();
      vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
        data: response({
          models: [{ id: "model-a" }],
          llama_swap_compatibility: compat({ eligibility: "unsupported", reason: "below_minimum" }),
        }),
        error: undefined,
      });
      render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

      await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

      expect(await screen.findByText("Retrieved 1 models.")).toBeInTheDocument();
      expect(screen.getByText(/llama-swap v100 is not supported \(minimum v999\)/)).toBeInTheDocument();
      expect(screen.getByText(/You can still save this provider/)).toBeInTheDocument();
      expect(screen.queryByText(/v263/)).not.toBeInTheDocument();
    });

    it("offers a retry for unknown eligibility and still allows saving", async () => {
      const user = userEvent.setup();
      const onSuccess = vi.fn();
      vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
        data: response({
          llama_swap_compatibility: compat({
            actual_version: null,
            eligibility: "unknown",
            reason: "version_timeout",
          }),
        }),
        error: undefined,
      });
      mutate.mockImplementation((_payload, options) => options?.onSuccess?.(llamaSwapProvider));
      render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={onSuccess} />);

      await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

      expect(
        await screen.findByText(/Could not confirm whether this llama-swap version is supported/),
      ).toBeInTheDocument();
      expect(screen.getByText("The version check timed out.")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Retry connection test" })).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Update Provider" }));
      await waitFor(() => expect(onSuccess).toHaveBeenCalledWith(llamaSwapProvider));
    });

    it("keeps supported compatibility visible next to a structured model failure", async () => {
      const user = userEvent.setup();
      vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
        data: {
          models: [],
          warnings: [],
          model_test_status: "error",
          model_test_error_code: "error.provider.draftTestTimeout",
          llama_swap_compatibility: compat({}),
        },
        error: undefined,
      });
      render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

      await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

      expect(await screen.findByText(/llama-swap v100 is supported \(minimum v999\)/)).toBeInTheDocument();
    });

    it("resets the result on a connection change but not on a name change", async () => {
      const user = userEvent.setup();
      vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
        data: response({ llama_swap_compatibility: compat({}) }),
        error: undefined,
      });
      render(<EditProviderDialog open onOpenChange={vi.fn()} provider={llamaSwapProvider} onSuccess={vi.fn()} />);

      await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
      expect(await screen.findByText(/llama-swap v100 is supported/)).toBeInTheDocument();

      await user.type(screen.getByLabelText(/Display Name/), " renamed");
      expect(screen.getByText(/llama-swap v100 is supported/)).toBeInTheDocument();

      await user.type(screen.getByLabelText(/API Key/), "secret");
      expect(screen.queryByText(/llama-swap v100 is supported/)).not.toBeInTheDocument();
      expect(screen.queryByText("secret")).not.toBeInTheDocument();
    });

    it("shows no compatibility row for non-llama-swap providers", async () => {
      const user = userEvent.setup();
      render(<EditProviderDialog open onOpenChange={vi.fn()} provider={provider} onSuccess={vi.fn()} />);

      await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

      expect(await screen.findByText("No models returned for this draft.")).toBeInTheDocument();
      expect(screen.queryByText(/llama-swap v/)).not.toBeInTheDocument();
    });
  });
});
