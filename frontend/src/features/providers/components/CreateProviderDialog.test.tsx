import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { testProviderDraftModelApiAdminProvidersTestsPost } from "@/types/api/sdk.gen";
import type { ProviderDraftModelTestResponse, ProviderResponse } from "@/types/api/types.gen";
import { trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { CreateProviderDialog } from "./CreateProviderDialog";

const createMutate = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useProviders", () => ({
  useCreateProvider: () => ({ mutate: createMutate, isPending: false }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  testProviderDraftModelApiAdminProvidersTestsPost: vi.fn(),
}));

const unsupported: ProviderDraftModelTestResponse = {
  models: [{ id: "model-a" }],
  warnings: [],
  model_test_status: "success",
  model_test_error_code: null,
  llama_swap_compatibility: {
    actual_version: "v100",
    eligibility: "unsupported",
    minimum_supported_version: "v999",
    reason: "below_minimum",
  },
};

const selectLlamaSwap = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(screen.getByRole("radio", { name: "Llama Swap" }));
  await user.type(screen.getByLabelText("Base URL*"), "https://draft.example/v1");
};

describe("CreateProviderDialog llama-swap compatibility", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({
      data: unsupported,
      error: undefined,
    });
  });

  it("shows model success and unsupported compatibility separately using the response minimum", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);
    await selectLlamaSwap(user);

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

    expect(await screen.findByText("Retrieved 1 models.")).toBeInTheDocument();
    expect(screen.getByText(/llama-swap v100 is not supported \(minimum v999\)/)).toBeInTheDocument();
    expect(screen.queryByText(/v263/)).not.toBeInTheDocument();
  });

  it("does not block saving after an unsupported result", async () => {
    const user = userEvent.setup();
    const saved: ProviderResponse = {
      id: trustedProviderId("ls"),
      name: "Llama Swap",
      provider_type: "llama_swap",
      base_url: "https://draft.example/v1",
      timeout_seconds: trustedDurationSeconds(30),
      stream_first_token_timeout_seconds: trustedDurationSeconds(60),
      stream_inter_chunk_timeout_seconds: trustedDurationSeconds(15),
      model_management_url: null,
      is_active: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };
    createMutate.mockImplementation((_payload, options) => options?.onSuccess?.(saved));
    const onSuccess = vi.fn();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={onSuccess} />);
    await selectLlamaSwap(user);
    await user.type(screen.getByLabelText("Provider ID*"), "ls");
    await user.type(screen.getByLabelText(/Display Name/), "Llama Swap");
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    await screen.findByText(/is not supported/);

    await user.click(screen.getByRole("button", { name: "Create Provider" }));

    await waitFor(() => expect(onSuccess).toHaveBeenCalledWith(saved));
  });

  it("clears the result when the base URL changes or the provider type changes away", async () => {
    const user = userEvent.setup();
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);
    await selectLlamaSwap(user);
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    await screen.findByText(/is not supported/);

    await user.type(screen.getByLabelText("Base URL*"), "x");
    expect(screen.queryByText(/is not supported/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    await screen.findByText(/is not supported/);
    await user.click(screen.getByRole("radio", { name: "OpenAI Compatible" }));
    expect(screen.queryByText(/is not supported/)).not.toBeInTheDocument();
  });

  it("rejects a late response after the draft changed", async () => {
    const user = userEvent.setup();
    let resolveRequest: (value: { data: ProviderDraftModelTestResponse; error?: undefined }) => void = () => {};
    const request = new Promise<{ data: ProviderDraftModelTestResponse; error?: undefined }>((resolve) => {
      resolveRequest = resolve;
    });
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockReturnValueOnce(request);
    render(<CreateProviderDialog open onOpenChange={vi.fn()} onSuccess={vi.fn()} />);
    await selectLlamaSwap(user);
    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));

    await user.type(screen.getByLabelText("Base URL*"), "x");
    resolveRequest({ data: unsupported });

    await waitFor(() => expect(testProviderDraftModelApiAdminProvidersTestsPost).toHaveBeenCalledOnce());
    expect(screen.queryByText(/is not supported/)).not.toBeInTheDocument();
    expect(screen.queryByText("Retrieved 1 models.")).not.toBeInTheDocument();
  });
});
