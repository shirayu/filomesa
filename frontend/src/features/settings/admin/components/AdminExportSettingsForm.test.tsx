import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import * as useSettingsModule from "@/hooks/resources/useSettings";
import { adminSettingsInputConstraintFixtures } from "@/test/utils/settings-input-constraints.admin.fixture";
import { mockSystemSettingsResponse } from "@/test/utils/system-settings-fixture";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import { trustedDurationSeconds } from "@/types/semantic-types.gen";
import { AdminExportSettingsForm } from "./AdminExportSettingsForm";

vi.mock("@/hooks/resources/useSettings", () => ({
  useUpdateExportLimitSettings: vi.fn(),
}));

type RegisteredPageActions = AdminSettingsPageFormActions & {
  onDiscard: () => void;
  onSave: () => Promise<void>;
};

function isRegisteredPageActions(actions: AdminSettingsPageFormActions | null): actions is RegisteredPageActions {
  return actions !== null && typeof actions.onSave === "function" && typeof actions.onDiscard === "function";
}

function requirePageActions(actions: AdminSettingsPageFormActions | null): RegisteredPageActions {
  if (!isRegisteredPageActions(actions)) {
    throw new Error("Expected registered page actions");
  }
  return actions;
}

function getInput(field: string) {
  const input = screen.getAllByRole("spinbutton").find((candidate) => candidate.getAttribute("id") === field);
  if (!input) throw new Error(`Missing numeric input: ${field}`);
  return input;
}

const exportFixtures = adminSettingsInputConstraintFixtures.filter((fixture) => fixture.surface === "admin-export");

describe("AdminExportSettingsForm", () => {
  const mockMutate = vi.fn();
  const mockMutateAsync = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockMutateAsync.mockResolvedValue(mockSystemSettingsResponse());
    vi.mocked(useSettingsModule.useUpdateExportLimitSettings).mockReturnValue(
      createMockMutationResult({ mutate: mockMutate, mutateAsync: mockMutateAsync, isPending: false }),
    );
  });

  it.each(exportFixtures)("connects $field to the reviewed input boundary", (fixture) => {
    render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    const input = getInput(fixture.field);
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("step", String(fixture.step));
    expect(input).not.toHaveAttribute("max");
  });

  it.each(exportFixtures)("blocks invalid $field values before mutation", async (fixture) => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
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

  it("submits retention and archive-size settings from the admin form", async () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(getInput("export_job_retention_seconds"), { target: { value: "172800" } });
    fireEvent.change(getInput("export_job_max_archive_bytes"), { target: { value: "4294967296" } });
    await waitFor(() => expect(pageActions?.isDirty).toBe(true));

    await act(async () => {
      await requirePageActions(pageActions).onSave();
    });

    expect(mockMutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        export_job_retention_seconds: 172800,
        export_job_max_archive_bytes: 4294967296,
      }),
    );
  });

  it("keeps an edited field and refreshes a clean field from a new saved snapshot", () => {
    let pageActions: AdminSettingsPageFormActions | null = null;
    const initial = mockSystemSettingsResponse();
    const view = render(
      <AdminExportSettingsForm
        settings={initial}
        onEditSuccess={vi.fn()}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    fireEvent.change(getInput("zip_max_sessions"), { target: { value: "45" } });
    const refreshed = mockSystemSettingsResponse();
    refreshed.export.export_job_retention_seconds = trustedDurationSeconds(172800);
    view.rerender(
      <AdminExportSettingsForm
        settings={refreshed}
        onEditSuccess={vi.fn()}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );

    expect(getInput("zip_max_sessions")).toHaveValue(45);
    expect(getInput("export_job_retention_seconds")).toHaveValue(172800);
    const latestActions = requirePageActions(pageActions);
    expect(latestActions.isDirty).toBe(true);
    act(() => latestActions.onDiscard());
    expect(getInput("zip_max_sessions")).toHaveValue(30);
  });

  it("keeps edits made during save while applying server corrections to untouched fields", async () => {
    let resolveMutation: ((settings: ReturnType<typeof mockSystemSettingsResponse>) => void) | undefined;
    let pageActions: AdminSettingsPageFormActions | null = null;
    const view = render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );
    fireEvent.change(getInput("zip_max_sessions"), { target: { value: "45" } });
    mockMutateAsync.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveMutation = resolve;
        }),
    );
    let savePromise: Promise<void> | undefined;
    act(() => {
      savePromise = Promise.resolve(requirePageActions(pageActions).onSave());
    });
    await waitFor(() => expect(mockMutateAsync).toHaveBeenCalledOnce());

    fireEvent.change(getInput("zip_max_sessions"), { target: { value: "50" } });
    const response = mockSystemSettingsResponse();
    response.export.zip_max_sessions = 45;
    response.export.export_job_retention_seconds = trustedDurationSeconds(172800);
    view.rerender(
      <AdminExportSettingsForm
        settings={response}
        onEditSuccess={vi.fn()}
        setPageFormActions={(actions) => {
          pageActions = actions;
        }}
        category="media"
      />,
    );
    await act(async () => {
      resolveMutation?.(response);
      await savePromise;
    });

    expect(getInput("zip_max_sessions")).toHaveValue(50);
    expect(getInput("export_job_retention_seconds")).toHaveValue(172800);
    await waitFor(() => expect(pageActions?.isDirty).toBe(true));
  });

  it("offers to reset an edited field to the shipped default of 30 sessions", async () => {
    render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();

    fireEvent.change(getInput("zip_max_sessions"), { target: { value: "5" } });
    const resetButton = await screen.findByRole("button", { name: "Reset to default" });
    expect(screen.getByText("Default: 30")).toBeInTheDocument();

    fireEvent.click(resetButton);

    await waitFor(() => expect(getInput("zip_max_sessions")).toHaveValue(30));
    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("formats the byte size shown beside a field from the edited value, not the saved one", async () => {
    render(
      <AdminExportSettingsForm
        settings={mockSystemSettingsResponse()}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="media"
      />,
    );

    fireEvent.change(getInput("zip_import_max_archive_bytes"), { target: { value: "1048576" } });

    expect(await screen.findByText(/\(1 MiB\)/)).toBeInTheDocument();
  });
});
