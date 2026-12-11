import { type MutateOptions, type MutationFunctionContext, QueryClient } from "@tanstack/react-query";
import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import * as useProvidersModule from "@/hooks/api/useProviders";
import {
  createMockMutationResult,
  createMockQueryError,
  createMockQueryLoading,
  createMockQuerySuccess,
  render,
} from "@/test/utils/test-utils";
import { requireHtmlElement } from "@/test/utils/typed-test-fixtures";
import type {
  CreateProviderRequestWritable,
  DeleteProviderResponse,
  HttpValidationError,
  ListProvidersResponse,
  ProviderDraftModelTestResponse,
  ProviderResponse,
  UpdateProviderRequestWritable,
} from "@/types/api/types.gen";
import { type ProviderId, trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { ProvidersPage } from "./providers";

const mockDraftModelTest = vi.hoisted(() => vi.fn());
const mockHandleError = vi.hoisted(() => vi.fn());
const mockHandleSuccess = vi.hoisted(() => vi.fn());
const mockExtractErrorMessage = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useProviders", () => ({
  useProviders: vi.fn(),
  useCreateProvider: vi.fn(),
  useUpdateProvider: vi.fn(),
  useDeleteProvider: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
    handleSuccess: mockHandleSuccess,
    extractErrorMessage: mockExtractErrorMessage,
  }),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    testProviderDraftModelApiAdminProvidersTestsPost: (...args: Parameters<typeof mockDraftModelTest>) =>
      mockDraftModelTest(...args),
  };
});

const openaiProviderId = trustedProviderId("openai");
const openai2ProviderId = trustedProviderId("openai-2");

const createProvider = (overrides: Partial<ProviderResponse> = {}): ProviderResponse => ({
  id: openaiProviderId,
  name: "OpenAI",
  provider_type: "openai_compatible",
  base_url: "https://api.openai.com/v1",
  timeout_seconds: trustedDurationSeconds(30),
  model_management_url: null,
  is_active: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  ...overrides,
});

describe("ProvidersPage", () => {
  const mockUseProviders = vi.mocked(useProvidersModule.useProviders);
  const mockUseCreateProvider = vi.mocked(useProvidersModule.useCreateProvider);
  const mockUseUpdateProvider = vi.mocked(useProvidersModule.useUpdateProvider);
  const mockUseDeleteProvider = vi.mocked(useProvidersModule.useDeleteProvider);

  const refetch = vi.fn();
  const createMutate = vi.fn();
  const updateMutate = vi.fn();
  const mutationContext: MutationFunctionContext = { client: new QueryClient(), meta: undefined, mutationKey: [] };
  const deleteMutate = vi.fn(
    (_: ProviderId, options?: MutateOptions<DeleteProviderResponse | undefined, HttpValidationError, ProviderId>) =>
      options?.onSuccess?.(undefined, _, undefined, mutationContext),
  );

  beforeEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    mockExtractErrorMessage.mockImplementation((error: unknown, fallback: string) =>
      typeof error === "string" ? error : fallback,
    );

    mockUseProviders.mockReturnValue(
      createMockQuerySuccess<ListProvidersResponse | undefined, HttpValidationError>(
        {
          providers: [createProvider(), createProvider({ id: openai2ProviderId, name: "OpenAI 2" })],
        },
        { refetch },
      ),
    );

    mockUseCreateProvider.mockReturnValue(
      createMockMutationResult<ProviderResponse | undefined, HttpValidationError, CreateProviderRequestWritable>({
        mutate: createMutate,
        isPending: false,
      }),
    );
    mockUseUpdateProvider.mockReturnValue(
      createMockMutationResult<
        ProviderResponse | undefined,
        HttpValidationError,
        { id: ProviderId } & UpdateProviderRequestWritable
      >({
        mutate: updateMutate,
        isPending: false,
      }),
    );
    mockUseDeleteProvider.mockReturnValue(
      createMockMutationResult<DeleteProviderResponse | undefined, HttpValidationError, ProviderId>({
        mutate: deleteMutate,
        isPending: false,
      }),
    );
  });

  it("renders providers list", () => {
    render(<ProvidersPage />);

    expect(screen.getByText("Provider Management")).toBeInTheDocument();
    expect(screen.getByText("LLM Providers")).toBeInTheDocument();
    expect(screen.getByText("openai")).toBeInTheDocument();
    expect(screen.getByText("openai-2")).toBeInTheDocument();
  });

  it("keeps secondary provider columns out of the compact table and exposes row actions through a menu", async () => {
    const user = userEvent.setup();
    render(<ProvidersPage />);

    expect(screen.getByRole("columnheader", { name: "ID" })).toHaveClass("hidden", "sm:table-cell");
    expect(screen.getByRole("columnheader", { name: "Base URL" })).toHaveClass("hidden", "sm:table-cell");

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    await user.click(within(requireHtmlElement(row)).getByTestId("provider-actions-menu"));

    expect(screen.getByRole("menuitem", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Delete" })).toBeInTheDocument();

    await user.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(await screen.findByRole("heading", { name: "Edit Provider" })).toBeInTheDocument();
  });

  it("shows loading state", () => {
    mockUseProviders.mockReturnValue(createMockQueryLoading<ListProvidersResponse, HttpValidationError>());

    render(<ProvidersPage />);
    expect(screen.getByText("Loading...")).toBeInTheDocument();
  });

  it("shows error state", () => {
    mockUseProviders.mockReturnValue(
      createMockQueryError<ListProvidersResponse, HttpValidationError>({
        detail: [{ loc: [], msg: "boom", type: "value_error" }],
      }),
    );

    render(<ProvidersPage />);
    expect(screen.getByText("Failed to load providers: boom")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });

  it("opens create dialog", async () => {
    const user = userEvent.setup();
    render(<ProvidersPage />);

    await user.click(screen.getByRole("button", { name: "Add Provider" }));
    const createDialog = await screen.findByRole("dialog");
    expect(within(createDialog).getByRole("heading", { name: "Create Provider" })).toBeInTheDocument();
  });

  it("opens edit dialog", async () => {
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    const rowButtons = Array.from(requireHtmlElement(row).querySelectorAll("button"));

    fireEvent.click(rowButtons[0]);
    const editDialog = await screen.findByRole("dialog");
    expect(within(editDialog).getByRole("heading", { name: "Edit Provider" })).toBeInTheDocument();
  });

  it("resets an edit draft when the same provider row is reopened", async () => {
    const user = userEvent.setup();
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    const editButton = requireHtmlElement(row).querySelectorAll("button")[0];
    fireEvent.click(editButton);
    await user.clear(screen.getByLabelText(/Display Name/));
    await user.type(screen.getByLabelText(/Display Name/), "Unsaved provider");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.click(editButton);

    expect(screen.getByLabelText(/Display Name/)).toHaveValue("OpenAI 2");
  });

  it("opens delete dialog", async () => {
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    const rowButtons = Array.from(requireHtmlElement(row).querySelectorAll("button"));

    fireEvent.click(rowButtons[1]);
    const deleteDialog = await screen.findByRole("alertdialog");
    expect(within(deleteDialog).getByRole("heading", { name: "Delete Provider" })).toBeInTheDocument();
  });

  it("runs delete success flow then refetches", async () => {
    const user = userEvent.setup();
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    const rowButtons = Array.from(requireHtmlElement(row).querySelectorAll("button"));

    fireEvent.click(rowButtons[1]);
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(deleteMutate).toHaveBeenCalledWith(openai2ProviderId, expect.any(Object));

    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("shows provider-specific partial error in edit dialog model test", async () => {
    const user = userEvent.setup();
    const response: ProviderDraftModelTestResponse = {
      models: [{ id: "model-a" }],
      warnings: ["model_entry_skipped"],
      model_test_status: "success",
      model_test_error_code: null,
      llama_swap_compatibility: null,
    };
    mockDraftModelTest.mockResolvedValue({ data: response });
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    fireEvent.click(requireHtmlElement(row).querySelectorAll("button")[0]);

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("Retrieved 1 models with 1 skipped entries.")).toBeInTheDocument();
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("shows extracted error message when model test throws", async () => {
    const user = userEvent.setup();
    const thrown = new Error("network down");
    mockDraftModelTest.mockRejectedValue(thrown);
    mockExtractErrorMessage.mockReturnValue("network down");
    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    fireEvent.click(requireHtmlElement(row).querySelectorAll("button")[0]);

    await user.click(screen.getByRole("button", { name: "Test Model Fetch" }));
    expect(await screen.findByText("network down")).toBeInTheDocument();
    expect(mockHandleError).toHaveBeenCalledWith(thrown, "Failed to retrieve models.");
  });

  it("shows is_active and provider info link as separate, independent cells", () => {
    mockUseProviders.mockReturnValue(
      createMockQuerySuccess<ListProvidersResponse | undefined, HttpValidationError>(
        { providers: [createProvider({ id: openai2ProviderId, name: "OpenAI 2", is_active: false })] },
        { refetch },
      ),
    );

    render(<ProvidersPage />);

    const row = screen.getByText("openai-2").closest("tr");
    expect(row).not.toBeNull();
    expect(within(requireHtmlElement(row)).getByText("Inactive")).toBeInTheDocument();
    expect(within(requireHtmlElement(row)).getByRole("link", { name: "Open provider info" })).toHaveAttribute(
      "href",
      "/providers/openai-2",
    );
  });
});
