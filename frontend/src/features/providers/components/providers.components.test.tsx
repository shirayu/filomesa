import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { PROVIDER_DEFAULTS } from "@/types/api/contracts.gen";
import type { ProviderResponse } from "@/types/api/types.gen";
import { trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { CreateProviderDialog } from "./CreateProviderDialog";
import { DeleteProviderDialog } from "./DeleteProviderDialog";

const createMutate = vi.hoisted(() => vi.fn());
const deleteMutate = vi.hoisted(() => vi.fn());
const draftModelTest = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useProviders", () => ({
  useCreateProvider: () => ({ mutate: createMutate, isPending: false }),
  useDeleteProvider: () => ({ mutate: deleteMutate, isPending: false }),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    testProviderDraftModelApiAdminProvidersTestsPost: (...args: Parameters<typeof draftModelTest>) =>
      draftModelTest(...args),
  };
});

const providerBase: ProviderResponse = {
  id: trustedProviderId("openai-2"),
  name: "OpenAI 2",
  provider_type: "openai_compatible",
  base_url: "https://api.openai.com/v1",
  timeout_seconds: trustedDurationSeconds(30),
  stream_first_token_timeout_seconds: trustedDurationSeconds(60),
  stream_inter_chunk_timeout_seconds: trustedDurationSeconds(30),
  model_management_url: null,
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const selectOpenAICompatible = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(screen.getByRole("radio", { name: "OpenAI Compatible" }));
};

describe("Provider components", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    draftModelTest.mockResolvedValue({
      data: {
        models: [],
        warnings: [],
        model_test_status: "success",
        model_test_error_code: null,
        llama_swap_compatibility: null,
      },
    });
  });

  it("create dialog quick-fill works and reserved id does not submit", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    expect(screen.getByRole("heading", { level: 3, name: "Provider configuration" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Connection test" })).toBeInTheDocument();
    expect(screen.getByText("Provider ID cannot be changed after creation.")).toHaveClass("text-destructive");
    const baseUrlInput = screen.getByLabelText("Base URL*");
    expect(baseUrlInput).toHaveValue("");
    await selectOpenAICompatible(user);
    await user.click(screen.getByRole("button", { name: "Quick fill" }));
    expect(baseUrlInput).toHaveValue("https://api.openai.com/v1");

    await user.type(screen.getByLabelText("Provider ID*"), "__default__");
    await user.type(screen.getByLabelText("Display Name*"), "Reserved");
    await user.click(screen.getByRole("button", { name: "Create Provider" }));
    expect(createMutate).not.toHaveBeenCalled();
  });

  it("create dialog submits trimmed optional fields only when present", async () => {
    const user = userEvent.setup();
    const onSuccess = vi.fn();
    createMutate.mockImplementation((_payload, opts) => opts?.onSuccess?.(providerBase));
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={onSuccess} />);

    await selectOpenAICompatible(user);
    await user.type(screen.getByLabelText("Provider ID*"), "local-openai");
    await user.type(screen.getByLabelText("Display Name*"), "Local OpenAI");
    await user.type(screen.getByLabelText("Base URL*"), "https://example.com/v1");
    await user.clear(screen.getByLabelText("API Key"));
    await user.type(screen.getByLabelText("API Key"), "   ");
    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), { target: { value: "45" } });
    await user.click(screen.getByRole("button", { name: "Create Provider" }));

    await waitFor(() =>
      expect(createMutate).toHaveBeenCalledWith(
        {
          id: "local-openai",
          name: "Local OpenAI",
          provider_type: "openai_compatible",
          base_url: "https://example.com/v1",
          timeout_seconds: 45,
          stream_first_token_timeout_seconds: PROVIDER_DEFAULTS.stream_first_token_timeout_seconds,
          stream_inter_chunk_timeout_seconds: PROVIDER_DEFAULTS.stream_inter_chunk_timeout_seconds,
          is_active: true,
        },
        expect.any(Object),
      ),
    );
    expect(onSuccess).toHaveBeenCalledTimes(1);
  });

  it("creates a provider with configurable streaming timeouts and rejects an invalid chunk timeout", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    await selectOpenAICompatible(user);
    const firstTokenTimeout = screen.getByLabelText("First token timeout (seconds)");
    const chunkTimeout = screen.getByLabelText("Chunk interval timeout (seconds)");
    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), { target: { value: "40" } });
    fireEvent.change(firstTokenTimeout, { target: { value: "25" } });
    fireEvent.change(chunkTimeout, { target: { value: "41" } });
    await user.type(screen.getByLabelText("Provider ID*"), "streaming-provider");
    await user.type(screen.getByLabelText("Display Name*"), "Streaming Provider");
    await user.type(screen.getByLabelText("Base URL*"), "https://example.com/v1");
    await user.click(screen.getByRole("button", { name: "Create Provider" }));

    expect(await screen.findByText("Chunk timeout must not exceed request timeout")).toBeInTheDocument();
    expect(createMutate).not.toHaveBeenCalled();

    fireEvent.change(chunkTimeout, { target: { value: "35" } });
    await user.click(screen.getByRole("button", { name: "Create Provider" }));
    await waitFor(() =>
      expect(createMutate).toHaveBeenCalledWith(
        expect.objectContaining({
          stream_first_token_timeout_seconds: 25,
          stream_inter_chunk_timeout_seconds: 35,
        }),
        expect.any(Object),
      ),
    );
    expect(screen.getByText(/Changes apply to new requests after saving/)).toBeInTheDocument();
  });

  it("create dialog exposes llama-swap management URL and includes it in the payload", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    await user.click(screen.getByRole("radio", { name: "Llama Swap" }));
    await screen.findByLabelText("Model Management URL");
    expect(screen.getByText("Llama Swap-specific settings")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Base URL*"), "https://example.com/v1");
    await user.type(screen.getByLabelText("Provider ID*"), "llama-swap");
    await user.type(screen.getByLabelText("Display Name*"), "Llama Swap");
    await user.type(screen.getByLabelText("API Key"), "secret");
    await user.clear(screen.getByLabelText("Model Management URL"));
    await user.type(screen.getByLabelText("Model Management URL"), "https://example.com/admin");
    await user.click(screen.getByRole("button", { name: "Create Provider" }));

    await waitFor(() =>
      expect(createMutate).toHaveBeenCalledWith(
        expect.objectContaining({
          id: "llama-swap",
          provider_type: "llama_swap",
          base_url: "https://example.com/v1",
          api_key: "secret",
          model_management_url: "https://example.com/admin",
        }),
        expect.any(Object),
      ),
    );
  });

  it("create dialog exposes the generated llama-swap model load timeout and includes it in the payload", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    await user.click(screen.getByRole("radio", { name: "Llama Swap" }));
    const timeoutInput = await screen.findByLabelText("Model load timeout (seconds)");
    expect(timeoutInput).toHaveValue(Number(PROVIDER_DEFAULTS.stream_model_load_timeout_seconds));
    await user.type(screen.getByLabelText("Base URL*"), "https://example.com/v1");
    await user.type(screen.getByLabelText("Provider ID*"), "llama-swap-timeout");
    await user.type(screen.getByLabelText("Display Name*"), "Llama Swap Timeout");
    await user.click(screen.getByRole("button", { name: "Create Provider" }));

    await waitFor(() =>
      expect(createMutate).toHaveBeenCalledWith(
        expect.objectContaining({
          provider_type: "llama_swap",
          stream_model_load_timeout_seconds: PROVIDER_DEFAULTS.stream_model_load_timeout_seconds,
        }),
        expect.any(Object),
      ),
    );
  });

  it("keeps saved llama-swap readback out of the create dialog", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    expect(screen.queryByText("Llama Swap cold-start settings")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Llama Swap" }));

    expect(screen.queryByText("Llama-swap cold start")).not.toBeInTheDocument();
    expect(screen.queryByText("Saved llama-swap configuration")).not.toBeInTheDocument();
  });

  it("tests the current Create draft without a provider ID or saved configuration", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);

    await user.click(screen.getByRole("radio", { name: "Llama Swap" }));
    await user.type(screen.getByLabelText("Base URL*"), "https://draft.example/v1");
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

    await waitFor(() => {
      expect(draftModelTest).toHaveBeenCalledWith({
        client: expect.anything(),
        body: {
          provider_type: "llama_swap",
          base_url: "https://draft.example/v1",
          timeout_seconds: PROVIDER_DEFAULTS.timeout_seconds,
          stream_model_load_timeout_seconds: PROVIDER_DEFAULTS.stream_model_load_timeout_seconds,
        },
      });
    });
  });

  it("create dialog resets edits when it is closed", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<CreateProviderDialog open onOpenChange={onOpenChange} onSuccess={vi.fn()} />);

    await user.type(screen.getByLabelText("Provider ID*"), "draft-provider");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(screen.getByLabelText("Provider ID*")).toHaveValue("");
  });

  it("delete dialog allows provider deletion", async () => {
    const user = userEvent.setup();
    const onSuccess = vi.fn();
    deleteMutate.mockImplementation((_id, opts) => opts?.onSuccess?.());
    render(<DeleteProviderDialog open onOpenChange={vi.fn()} provider={providerBase} onSuccess={onSuccess} />);
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(deleteMutate).toHaveBeenCalledWith(trustedProviderId("openai-2"), expect.any(Object));
    expect(onSuccess).toHaveBeenCalled();
  });
});
