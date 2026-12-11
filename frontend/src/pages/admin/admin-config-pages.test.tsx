import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useSystemSettings } from "@/hooks/resources/useSettings";
import { withMockMaintenance } from "@/test/utils/system-settings-fixture";
import { createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type { HttpValidationError, SystemSettingsResponse } from "@/types/api/types.gen";
import {
  trustedByteSize,
  trustedDurationSeconds,
  trustedTokenCount,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { AdminLlmCatalogPage } from "./llm-catalog";
import { AdminMediaSettingsPage } from "./media/settings";

const mockUpdateModelSelectorSettingsMutateAsync = vi.fn();
const mockUpdateLlmCatalogSettingsMutateAsync = vi.fn();
const mockUseLlmCatalogStatus = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/resources/useSettings", () => ({
  useSystemSettings: vi.fn(),
  useUpdateMediaSettings: vi.fn().mockReturnValue({ mutate: vi.fn() }),
  useUpdateMediaCleanupPolicy: vi.fn().mockReturnValue({ mutate: vi.fn(), isPending: false }),
  useUpdateModelSelectorSettings: vi.fn(() => ({
    mutateAsync: mockUpdateModelSelectorSettingsMutateAsync,
    isPending: false,
  })),
  useUpdateLlmCatalogSettings: vi.fn(() => ({
    mutateAsync: mockUpdateLlmCatalogSettingsMutateAsync,
    isPending: false,
  })),
  useLlmCatalogStatus: () => mockUseLlmCatalogStatus(),
  useRefreshLlmCatalog: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
}));

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

const settings: SystemSettingsResponse = withMockMaintenance({
  cors: { origins: ["http://localhost:5173"], credentials: true, methods: ["GET"], headers: ["*"] },
  logging: { level: "INFO", format: "%(levelname)s" },
  llm_provider: {
    provider_type: "openai_compatible",
    base_url: "https://example.test/v1",
    api_key: "***",
    timeout_seconds: trustedDurationSeconds(30),
    model_management_url: "",
    stream_first_token_timeout_seconds: trustedDurationSeconds(60),
    stream_inter_chunk_timeout_seconds: trustedDurationSeconds(30),
  },
  database: { drivername: "postgresql+asyncpg", host: "localhost", port: 5432, database: "filomesa" },
  auth: {
    access_session_expire_seconds: trustedDurationSeconds(3600),
    refresh_token_expire_seconds: trustedDurationSeconds(2592000),
    cookie_secure: true,
    cookie_same_site: "lax",
    cookie_domain: null,
  },
  security: {
    x_content_type_options: "nosniff",
    referrer_policy: "same-origin",
    content_security_policy: "default-src 'self'",
  },
  media: {
    client_image_resize_policy: "user_configurable",
    active_client_image_resize_policy: "user_configurable",
    client_image_resize_apply_state: "applied",
    client_image_resize_max_side_px: 2048,
    active_client_image_resize_max_side_px: 2048,
    client_image_resize_max_bytes: trustedByteSize(2097152),
    active_client_image_resize_max_bytes: trustedByteSize(2097152),
    client_image_resize_avif_quality_ratio: 0.85,
    active_client_image_resize_avif_quality_ratio: 0.85,
    client_image_resize_strategy_apply_state: "applied",
    small_image_quality_threshold_bytes: trustedByteSize(153600),
    active_small_image_quality_threshold_bytes: trustedByteSize(153600),
    small_image_quality: 95,
    active_small_image_quality: 95,
    small_image_quality_apply_state: "applied",
    message_text_max_bytes: trustedByteSize(2000),
    active_message_text_max_bytes: trustedByteSize(2000),
    message_text_apply_state: "applied",
  },
  model_selector: {
    context_window_overrides: [],
  },
  llm_catalog: {
    fetch_url: "https://example.test/catalog.json",
    ttl_seconds: trustedDurationSeconds(3600),
  },
});

describe("admin config pages", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    mockUpdateModelSelectorSettingsMutateAsync.mockResolvedValue(settings);
    mockUpdateLlmCatalogSettingsMutateAsync.mockResolvedValue(settings);
    mockUseLlmCatalogStatus.mockReturnValue({ data: undefined });
    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(settings),
    );
  });

  it("renders three media settings sections with four nested groups", () => {
    render(<AdminMediaSettingsPage />);

    expect(screen.getByRole("heading", { name: "Image Processing", level: 2 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Text Attachments", level: 2 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Media Retention", level: 2 })).toBeInTheDocument();
    expect(screen.getByText("Client-Side Image Resize")).toBeInTheDocument();
    expect(screen.getByText("Client-Side Resize Strategy")).toBeInTheDocument();
    expect(screen.getByText("Small Image AVIF Quality")).toBeInTheDocument();
    expect(screen.getByText("Message Text Limits")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Media Maintenance" })).toHaveAttribute("href", ROUTES.ADMIN_MEDIA_ROOT);
    expect(screen.queryByText("Authentication Settings")).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Image Resize Policy" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Max Long Side (px)" })).toHaveValue(2048);
    expect(screen.getByRole("spinbutton", { name: "Message Text and Attachments Limit (bytes)" })).toHaveValue(2000);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("marks edited media fields with the shared dirty contract", async () => {
    const user = userEvent.setup();
    render(<AdminMediaSettingsPage />);

    const maxSideInput = screen.getByRole("spinbutton", { name: "Max Long Side (px)" });
    await user.clear(maxSideInput);
    await user.type(maxSideInput, "4096");

    expect(maxSideInput).toHaveAttribute("data-dirty", "true");
  });

  it("renders catalog and model selector settings on the LLM catalog page", () => {
    render(<AdminLlmCatalogPage />);

    expect(screen.getByText("Model Catalog")).toBeInTheDocument();
    expect(screen.getAllByText("Model Selector").length).toBeGreaterThan(0);
    expect(screen.getByText("LiteLLM")).toBeInTheDocument();
    expect(screen.queryByText("Database Settings")).not.toBeInTheDocument();
    expect(screen.getByText("Context window overrides")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders the fetched catalog time through the relative timestamp caller", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-11T00:00:00Z"));
    mockUseLlmCatalogStatus.mockReturnValue({
      data: {
        fetched_at: "2026-07-10T22:00:00Z",
        fetch_url: "https://example.test/catalog.json",
        model_count: 42,
      },
    });

    render(<AdminLlmCatalogPage />);

    expect(screen.getByText(/\(2 hours ago\)/)).toBeInTheDocument();
    expect(screen.getByText(/42/)).toBeInTheDocument();
  });

  it("marks edited model selector fields with the shared dirty contract", async () => {
    const user = userEvent.setup();
    render(<AdminLlmCatalogPage />);

    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    const idInput = screen.getByLabelText("Wire model ID");
    await user.type(idInput, "openai/gpt-4");

    expect(idInput).toHaveAttribute("data-dirty", "true");
  });

  it("saves only the catalog region when only catalog settings are dirty", async () => {
    const user = userEvent.setup();
    render(<AdminLlmCatalogPage />);

    const urlInput = screen.getByLabelText("Catalog fetch URL");
    await user.clear(urlInput);
    await user.type(urlInput, "https://example.test/new-catalog.json");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdateLlmCatalogSettingsMutateAsync).toHaveBeenCalledOnce());
    expect(mockUpdateLlmCatalogSettingsMutateAsync.mock.calls[0][0]).toEqual({
      fetch_url: "https://example.test/new-catalog.json",
      ttl_seconds: 3600,
    });
    expect(mockUpdateModelSelectorSettingsMutateAsync).not.toHaveBeenCalled();
  });

  it("saves dirty regions in catalog then model selector order", async () => {
    const user = userEvent.setup();
    mockUpdateLlmCatalogSettingsMutateAsync.mockResolvedValueOnce({
      ...settings,
      llm_catalog: { fetch_url: "https://example.test/new-catalog.json", ttl_seconds: trustedDurationSeconds(3600) },
    });
    mockUpdateModelSelectorSettingsMutateAsync.mockResolvedValueOnce({
      ...settings,
      model_selector: {
        context_window_overrides: [
          { model_id: trustedWireModelId("openai/gpt-4"), context_window_tokens: trustedTokenCount(128000) },
        ],
      },
    });
    render(<AdminLlmCatalogPage />);

    const urlInput = screen.getByLabelText("Catalog fetch URL");
    await user.clear(urlInput);
    await user.type(urlInput, "https://example.test/new-catalog.json");
    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    await user.type(screen.getByLabelText("Wire model ID"), "openai/gpt-4");
    const tokenInput = screen.getByLabelText("Context window tokens");
    await user.clear(tokenInput);
    await user.type(tokenInput, "128000");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdateModelSelectorSettingsMutateAsync).toHaveBeenCalledOnce());
    expect(mockUpdateLlmCatalogSettingsMutateAsync.mock.invocationCallOrder[0]).toBeLessThan(
      mockUpdateModelSelectorSettingsMutateAsync.mock.invocationCallOrder[0],
    );
    expect(mockUpdateModelSelectorSettingsMutateAsync.mock.calls[0][0]).toEqual({
      context_window_overrides: [{ model_id: "openai/gpt-4", context_window_tokens: 128000 }],
    });
  });

  it("keeps an unsaved model selector draft when a full settings refetch updates catalog", async () => {
    const user = userEvent.setup();
    const view = render(<AdminLlmCatalogPage />);

    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    await user.type(screen.getByLabelText("Wire model ID"), "openai/gpt-4");
    const tokenInput = screen.getByLabelText("Context window tokens");
    await user.clear(tokenInput);
    await user.type(tokenInput, "128000");

    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>({
        ...settings,
        llm_catalog: {
          fetch_url: "https://example.test/refetched-catalog.json",
          ttl_seconds: trustedDurationSeconds(7200),
        },
      }),
    );
    view.rerender(<AdminLlmCatalogPage />);

    expect(screen.getByDisplayValue("openai/gpt-4")).toBeInTheDocument();
    expect(screen.getByDisplayValue("128000")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdateModelSelectorSettingsMutateAsync).toHaveBeenCalledOnce());
    expect(mockUpdateModelSelectorSettingsMutateAsync.mock.calls[0][0]).toEqual({
      context_window_overrides: [{ model_id: "openai/gpt-4", context_window_tokens: 128000 }],
    });
    expect(mockUpdateLlmCatalogSettingsMutateAsync).not.toHaveBeenCalled();
  });

  it("does not start the model selector save when the catalog save fails", async () => {
    const user = userEvent.setup();
    mockUpdateLlmCatalogSettingsMutateAsync.mockRejectedValueOnce(new Error("catalog save failed"));
    render(<AdminLlmCatalogPage />);

    const urlInput = screen.getByLabelText("Catalog fetch URL");
    await user.clear(urlInput);
    await user.type(urlInput, "https://example.test/new-catalog.json");
    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    await user.type(screen.getByLabelText("Wire model ID"), "openai/gpt-4");
    await user.type(screen.getByLabelText("Context window tokens"), "128000");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdateLlmCatalogSettingsMutateAsync).toHaveBeenCalledOnce());
    expect(mockUpdateModelSelectorSettingsMutateAsync).not.toHaveBeenCalled();
    expect(await screen.findByText(/Failed to save LiteLLM catalog settings/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("shows an error when saving only the model selector region fails", async () => {
    const user = userEvent.setup();
    mockUpdateModelSelectorSettingsMutateAsync.mockRejectedValueOnce(new Error("model selector save failed"));
    render(<AdminLlmCatalogPage />);

    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    await user.type(screen.getByLabelText("Wire model ID"), "openai/gpt-4");
    await user.type(screen.getByLabelText("Context window tokens"), "128000");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText(/Failed to save context window overrides/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    expect(mockUpdateLlmCatalogSettingsMutateAsync).not.toHaveBeenCalled();
    expect(mockUpdateModelSelectorSettingsMutateAsync).toHaveBeenCalledOnce();
  });

  it("keeps the model selector dirty after a later region save fails", async () => {
    const user = userEvent.setup();
    mockUpdateModelSelectorSettingsMutateAsync.mockRejectedValueOnce(new Error("model selector save failed"));
    render(<AdminLlmCatalogPage />);

    const urlInput = screen.getByLabelText("Catalog fetch URL");
    await user.clear(urlInput);
    await user.type(urlInput, "https://example.test/new-catalog.json");
    await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
    await user.type(screen.getByLabelText("Wire model ID"), "openai/gpt-4");
    await user.type(screen.getByLabelText("Context window tokens"), "128000");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText(/LiteLLM catalog settings were saved/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    expect(mockUpdateLlmCatalogSettingsMutateAsync).toHaveBeenCalledOnce();
    expect(mockUpdateModelSelectorSettingsMutateAsync).toHaveBeenCalledOnce();
  });

  describe("model selector context window overrides", () => {
    const settingsWithOverride: SystemSettingsResponse = {
      ...settings,
      model_selector: {
        ...settings.model_selector,
        context_window_overrides: [
          { model_id: trustedWireModelId("openai/gpt-4"), context_window_tokens: trustedTokenCount(128000) },
        ],
      },
    };

    it("renders existing overrides on the LLM catalog page", () => {
      vi.mocked(useSystemSettings).mockReturnValue(
        createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(settingsWithOverride),
      );
      render(<AdminLlmCatalogPage />);

      expect(screen.getByDisplayValue("openai/gpt-4")).toBeInTheDocument();
      expect(screen.getByDisplayValue("128000")).toBeInTheDocument();
    });

    it("adds, edits, and saves an override without losing an unrelated field edit", async () => {
      const user = userEvent.setup();
      render(<AdminLlmCatalogPage />);

      await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
      const idInput = screen.getByLabelText("Wire model ID");
      const tokensInput = screen.getByLabelText("Context window tokens");
      await user.type(idInput, "openai/gpt-4");
      await user.type(tokensInput, "128000");

      const saveButton = screen.getByRole("button", { name: "Save" });
      await waitFor(() => expect(saveButton).toBeEnabled());
      await act(async () => {
        await user.click(saveButton);
      });

      await waitFor(() => expect(mockUpdateModelSelectorSettingsMutateAsync).toHaveBeenCalledOnce());
      const payload = mockUpdateModelSelectorSettingsMutateAsync.mock.calls[0][0];
      expect(payload.context_window_overrides).toEqual([{ model_id: "openai/gpt-4", context_window_tokens: 128000 }]);
    });

    it("disables save while an override has a duplicate model id", async () => {
      const user = userEvent.setup();
      vi.mocked(useSystemSettings).mockReturnValue(
        createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(settingsWithOverride),
      );
      render(<AdminLlmCatalogPage />);

      await user.click(screen.getByRole("button", { name: "+ Context window overrides" }));
      const idInputs = screen.getAllByLabelText("Wire model ID");
      const tokensInputs = screen.getAllByLabelText("Context window tokens");
      await user.type(idInputs[1], "openai/gpt-4");
      await user.type(tokensInputs[1], "64000");

      expect(screen.getAllByText("Wire model ID must be unique.")).toHaveLength(2);
      expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    });

    it("restores overrides to the saved snapshot on discard", async () => {
      const user = userEvent.setup();
      vi.mocked(useSystemSettings).mockReturnValue(
        createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(settingsWithOverride),
      );
      render(<AdminLlmCatalogPage />);

      const idInput = screen.getByDisplayValue("openai/gpt-4");
      await user.clear(idInput);
      await user.type(idInput, "openai/gpt-4o");

      const discardButton = screen.getByRole("button", { name: "Discard" });
      await waitFor(() => expect(discardButton).toBeEnabled());
      await user.click(discardButton);

      const confirmDialog = await screen.findByRole("alertdialog");
      await user.click(within(confirmDialog).getByRole("button", { name: "Discard" }));

      expect(screen.getByDisplayValue("openai/gpt-4")).toBeInTheDocument();
      expect(screen.queryByDisplayValue("openai/gpt-4o")).not.toBeInTheDocument();
    });
  });

  it("offers to reset the catalog URL and TTL to the shipped defaults without saving", async () => {
    const user = userEvent.setup();
    render(<AdminLlmCatalogPage />);

    // The fixture uses a custom URL and a 3600s TTL; the shipped defaults are the LiteLLM URL and 21600s.
    const resetButtons = screen.getAllByRole("button", { name: "Reset to default" });
    expect(resetButtons).toHaveLength(2);
    expect(screen.getByText("Default: 21600")).toBeInTheDocument();

    for (const button of resetButtons) {
      await user.click(button);
    }

    // Match the shipped file name rather than a full URL literal (URL domains are allow-listed by lint).
    expect(screen.getByLabelText("Catalog fetch URL")).toHaveDisplayValue(/\/model_prices_and_context_window\.json$/);
    expect(screen.getByRole("spinbutton", { name: /TTL/i })).toHaveValue(21600);
    expect(mockUpdateLlmCatalogSettingsMutateAsync).not.toHaveBeenCalled();
  });
});
