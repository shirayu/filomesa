import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import * as useSettingsModule from "@/hooks/resources/useSettings";
import { adminSettingsInputConstraintFixtures } from "@/test/utils/settings-input-constraints.admin.fixture";
import { withMockMaintenance } from "@/test/utils/system-settings-fixture";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { trustedByteSize, trustedDurationSeconds } from "@/types/semantic-types.gen";
import { AdminMediaSettingsForm } from "./AdminMediaSettingsForm";

vi.mock("@/hooks/resources/useSettings", () => ({
  useUpdateMediaCleanupPolicy: vi.fn(),
  useUpdateMediaSettings: vi.fn(),
}));

type RegisteredPageActions = AdminSettingsPageFormActions & {
  onDiscard: () => void;
  onSave: () => Promise<void>;
};

function isRegisteredPageActions(actions: AdminSettingsPageFormActions | null): actions is RegisteredPageActions {
  return actions !== null && typeof actions.onDiscard === "function" && typeof actions.onSave === "function";
}

function requirePageActions(actions: AdminSettingsPageFormActions | null): RegisteredPageActions {
  if (!isRegisteredPageActions(actions)) {
    throw new Error("Expected registered page actions");
  }
  return actions;
}

const mockSettings: SystemSettingsResponse = withMockMaintenance({
  cors: { origins: ["*"], credentials: false, methods: ["GET", "POST"], headers: ["Content-Type"] },
  logging: { level: "INFO", format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s" },
  llm_provider: {
    provider_type: "openai_compatible",
    base_url: "http://localhost:11434",
    api_key: "test-key",
    timeout_seconds: trustedDurationSeconds(60),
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
  security: { x_content_type_options: "nosniff", referrer_policy: "same-origin", content_security_policy: "" },
  media: {
    client_image_resize_policy: "user_configurable",
    active_client_image_resize_policy: "user_configurable",
    client_image_resize_apply_state: "applied",
    client_image_resize_max_side_px: 2048,
    active_client_image_resize_max_side_px: 2048,
    client_image_resize_max_bytes: trustedByteSize(2_097_152),
    active_client_image_resize_max_bytes: trustedByteSize(2_097_152),
    client_image_resize_avif_quality_ratio: 0.85,
    active_client_image_resize_avif_quality_ratio: 0.85,
    client_image_resize_strategy_apply_state: "applied",
    small_image_quality_threshold_bytes: trustedByteSize(153_600),
    active_small_image_quality_threshold_bytes: trustedByteSize(153_600),
    small_image_quality: 95,
    active_small_image_quality: 95,
    small_image_quality_apply_state: "applied",
    message_text_max_bytes: trustedByteSize(307_200),
    active_message_text_max_bytes: trustedByteSize(307_200),
    message_text_apply_state: "applied",
  },
  media_cleanup_policy: { mode: "never", delayed_seconds: null },
});

const mediaInputFixtures = adminSettingsInputConstraintFixtures.filter((fixture) => fixture.surface === "admin-media");
const mediaCleanupFixture = adminSettingsInputConstraintFixtures.find(
  (fixture) => fixture.surface === "admin-media-cleanup",
);

if (!mediaCleanupFixture) {
  throw new Error("Missing admin media cleanup fixture");
}

function getInput(field: string) {
  const input = screen.getAllByRole("spinbutton").find((candidate) => candidate.getAttribute("id") === field);
  if (!input) throw new Error(`Missing numeric input: ${field}`);
  return input;
}

describe("AdminMediaSettingsForm", () => {
  const mockMutate = vi.fn();
  const mockMutateAsync = vi.fn();
  const mockCleanupMutate = vi.fn();
  const mockOnEditSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockMutateAsync.mockResolvedValue(mockSettings);
    vi.mocked(useSettingsModule.useUpdateMediaCleanupPolicy).mockReturnValue(
      createMockMutationResult({ mutate: mockCleanupMutate, isPending: false }),
    );
    vi.mocked(useSettingsModule.useUpdateMediaSettings).mockReturnValue(
      createMockMutationResult({ mutate: mockMutate, mutateAsync: mockMutateAsync, isPending: false }),
    );
  });

  it("shows the restart message only for media groups with pending runtime values", () => {
    const { rerender } = render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.queryByText(/after the server restarts/i)).not.toBeInTheDocument();

    rerender(
      <AdminMediaSettingsForm
        settings={{
          ...mockSettings,
          media: { ...mockSettings.media, small_image_quality_apply_state: "pending_restart" },
        }}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.getByText(/after the server restarts/i)).toBeInTheDocument();
  });

  it("shows byte values as parenthesized human-readable hints", () => {
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.getByText("(2 MiB)")).toBeInTheDocument();
    expect(screen.getByText("(150 KiB)")).toBeInTheDocument();
    expect(screen.getByText("(300 KiB)")).toBeInTheDocument();
  });

  it.each(mediaInputFixtures)("connects $field to the reviewed input boundary", (fixture) => {
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    const input = getInput(fixture.field);
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("step", String(fixture.step));
    if (fixture.max === undefined) {
      expect(input).not.toHaveAttribute("max");
    } else {
      expect(input).toHaveAttribute("max", String(fixture.max));
    }
  });

  it.each(mediaInputFixtures)("blocks invalid $field values before mutation", async (fixture) => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(getInput(fixture.field), { target: { value: String(fixture.invalidValues[0]) } });
    await waitFor(() => expect(pageActions?.isDirty).toBe(true));

    await act(async () => {
      await requirePageActions(pageActions).onSave();
    });

    await waitFor(() => expect(pageActions?.hasErrors).toBe(true));
    expect(screen.getAllByRole("alert").length).toBeGreaterThan(0);
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("saves a message text limit above the former per-file limit", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(screen.getByDisplayValue("307200"), { target: { value: "500000" } });

    await waitFor(() => expect(pageActions?.isDirty).toBe(true));
    const actions = requirePageActions(pageActions);
    await act(async () => {
      await actions.onSave();
    });

    await waitFor(() => {
      expect(mockMutateAsync).toHaveBeenCalledOnce();
      expect(mockMutateAsync.mock.calls[0][0]).toEqual(expect.objectContaining({ message_text_max_bytes: 500_000 }));
    });
  });

  it("restores the current media values when the page discard action runs", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(screen.getByDisplayValue("153600"), { target: { value: "204800" } });

    await waitFor(() => expect(pageActions?.isDirty).toBe(true));
    const actions = requirePageActions(pageActions);
    act(() => {
      actions.onDiscard();
    });

    expect(screen.getByDisplayValue("153600")).toBeInTheDocument();
    await waitFor(() => expect(pageActions?.isDirty).toBe(false));
  });

  it("submits parsed numeric media settings through the page action", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(screen.getByDisplayValue("153600"), { target: { value: "204800" } });

    await waitFor(() => expect(pageActions?.isDirty).toBe(true));
    const actions = requirePageActions(pageActions);
    await act(async () => {
      await actions.onSave();
    });

    await waitFor(() => {
      expect(mockMutateAsync).toHaveBeenCalledOnce();
      expect(mockMutateAsync.mock.calls[0][0]).toEqual(
        expect.objectContaining({
          small_image_quality_threshold_bytes: 204_800,
          message_text_max_bytes: 307_200,
        }),
      );
    });
  });

  it("submits the cleanup policy through its dedicated settings endpoint", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    const { getByRole } = render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    await act(async () => {
      fireEvent.click(getByRole("radio", { name: "Delete unused media immediately" }));
    });
    await waitFor(() => expect(pageActions?.isDirty).toBe(true));
    const actions = requirePageActions(pageActions);
    await act(async () => {
      await actions.onSave();
    });

    expect(mockCleanupMutate).toHaveBeenCalledWith(
      { mode: "immediate", delayed_seconds: null },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    );
  });

  it("blocks an invalid delayed cleanup value before the cleanup mutation", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminMediaSettingsForm
        settings={{
          ...mockSettings,
          media_cleanup_policy: { mode: "delayed", delayed_seconds: trustedDurationSeconds(60) },
        }}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    const input = screen.getByRole("spinbutton", { name: "Delete unused media after (seconds)" });
    expect(input).toHaveAttribute("min", String(mediaCleanupFixture.min));
    expect(input).toHaveAttribute("step", String(mediaCleanupFixture.step));
    fireEvent.change(input, { target: { value: String(mediaCleanupFixture.invalidValues[0]) } });
    await waitFor(() => expect(pageActions?.isDirty).toBe(true));

    await act(async () => {
      await requirePageActions(pageActions).onSave();
    });

    await waitFor(() => expect(pageActions?.hasErrors).toBe(true));
    expect(screen.getAllByRole("alert").length).toBeGreaterThan(0);
    expect(mockCleanupMutate).not.toHaveBeenCalled();
  });

  it("offers to reset only the media values that differ from the shipped defaults", async () => {
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    // The fixture matches every shipped default except message_text_max_bytes (300 KiB vs 1 MiB).
    expect(screen.getAllByRole("button", { name: "Reset to default" })).toHaveLength(1);
    expect(screen.getByText("Default: 1 MiB")).toBeInTheDocument();

    fireEvent.change(getInput("client_image_resize_max_side_px"), { target: { value: "1024" } });
    await waitFor(() => expect(screen.getAllByRole("button", { name: "Reset to default" })).toHaveLength(2));

    for (const button of screen.getAllByRole("button", { name: "Reset to default" })) {
      fireEvent.click(button);
    }

    await waitFor(() => expect(getInput("message_text_max_bytes")).toHaveValue(1048576));
    expect(getInput("client_image_resize_max_side_px")).toHaveValue(2048);
    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("offers to reset a non-default resize policy to the labelled shipped default", async () => {
    render(
      <AdminMediaSettingsForm
        settings={{ ...mockSettings, media: { ...mockSettings.media, client_image_resize_policy: "disabled" } }}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.getByText("Default: User Configurable")).toBeInTheDocument();
    const policyTrigger = screen.getByRole("combobox", { name: "Image Resize Policy" });
    expect(policyTrigger).toHaveTextContent("Disabled (never resize)");

    fireEvent.click(screen.getAllByRole("button", { name: "Reset to default" })[0]);

    await waitFor(() => expect(policyTrigger).toHaveTextContent("User Configurable"));
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("offers to reset a non-default media cleanup policy to the shipped default (keep unused media)", async () => {
    render(
      <AdminMediaSettingsForm
        settings={{ ...mockSettings, media_cleanup_policy: { mode: "immediate", delayed_seconds: null } }}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.getByText("Default: Keep unused media")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Delete unused media immediately" })).toBeChecked();

    const resetButtons = screen.getAllByRole("button", { name: "Reset to default" });
    fireEvent.click(resetButtons[resetButtons.length - 1]);

    await waitFor(() => expect(screen.getByRole("radio", { name: "Keep unused media" })).toBeChecked());
    expect(mockCleanupMutate).not.toHaveBeenCalled();
  });

  it("does not offer a reset when the media cleanup policy already is the shipped default", () => {
    render(
      <AdminMediaSettingsForm
        settings={mockSettings}
        onEditSuccess={mockOnEditSuccess}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.queryByText("Default: Keep unused media")).not.toBeInTheDocument();
    // The fixture's only other non-default value is message_text_max_bytes, so the cleanup policy adds no reset.
    expect(screen.getAllByRole("button", { name: "Reset to default" })).toHaveLength(1);
  });
});
