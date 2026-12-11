import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId, buildWorkflowPresetId } from "@/test/utils/semantic-type-builders";
import type { WorkflowDefinition } from "../../automation/types";
import { WorkflowPresetDialog } from "./WorkflowPresetDialog";

const mockUseWorkflowPresets = vi.fn();
const mockUseImportWorkflowPreset = vi.fn();
const mockUpdatePreset = vi.fn();

vi.mock("@/hooks/api/useWorkflowPresets", () => ({
  useWorkflowPresets: (options?: unknown) => mockUseWorkflowPresets(options),
  useImportWorkflowPreset: (onSuccess?: () => void) => mockUseImportWorkflowPreset(onSuccess),
  useUpdateWorkflowPreset: () => ({ mutateAsync: mockUpdatePreset, isPending: false }),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params?.defaultValue !== undefined ? String(params.defaultValue) : key,
  }),
}));

const mockMutate = vi.fn();

const defaultMutationResult = { mutate: mockMutate, isPending: false };

const preset = (
  overrides: Partial<{
    preset_id: string;
    version: string;
    update_note: string;
    category: string;
    name: string;
    description: string | null;
  }> = {},
) => ({
  preset_id: "ui/reply",
  version: "2",
  update_note: "Improved suggestions",
  category: "ui",
  name: "Reply Suggestions",
  description: "Suggest replies to messages",
  ...overrides,
});

const presetTitleMatcher = (title: string) => (_text: string, element: Element | null) =>
  element?.classList.contains("truncate") === true && element.textContent === title;

describe("WorkflowPresetDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseImportWorkflowPreset.mockReturnValue(defaultMutationResult);
  });

  const renderDialog = (props: Partial<{ open: boolean; onOpenChange: () => void; onImported: () => void }> = {}) => {
    return render(
      <WorkflowPresetDialog
        open={props.open ?? true}
        onOpenChange={props.onOpenChange ?? vi.fn()}
        onImported={props.onImported ?? vi.fn()}
        workflows={[]}
        updatingWorkflowId={null}
        canManage
        onUpdatePreset={vi.fn()}
      />,
    );
  };

  it("shows loading state while fetching presets", () => {
    mockUseWorkflowPresets.mockReturnValue({ data: undefined, isLoading: true, isError: false });

    renderDialog();

    expect(screen.getByText("chat.parameters.workflows.presets.loading")).toBeInTheDocument();
  });

  it("does not request presets while the dialog is hidden", () => {
    mockUseWorkflowPresets.mockReturnValue({ data: undefined, isLoading: false, isError: false });

    renderDialog({ open: false });

    expect(mockUseWorkflowPresets).toHaveBeenCalledWith({ enabled: false });
  });

  it("requests presets when the dialog is open", () => {
    mockUseWorkflowPresets.mockReturnValue({ data: undefined, isLoading: true, isError: false });

    renderDialog({ open: true });

    expect(mockUseWorkflowPresets).toHaveBeenCalledWith({ enabled: true });
  });

  it("shows error state when fetch fails", () => {
    mockUseWorkflowPresets.mockReturnValue({ data: undefined, isLoading: false, isError: true });

    renderDialog();

    expect(screen.getByText("chat.parameters.workflows.presets.importError")).toBeInTheDocument();
  });

  it("shows empty state when no presets are available", () => {
    mockUseWorkflowPresets.mockReturnValue({ data: { presets: [] }, isLoading: false, isError: false });

    renderDialog();

    expect(screen.getByText("chat.parameters.workflows.presets.empty")).toBeInTheDocument();
  });

  it("filters presets by name without case sensitivity or surrounding whitespace", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [
          preset({ preset_id: "ui/reply", name: "Reply Suggestions" }),
          preset({ preset_id: "ui/translate", name: "Translation" }),
        ],
      },
      isLoading: false,
      isError: false,
    });

    renderDialog();
    await user.type(
      screen.getByRole("textbox", { name: "chat.parameters.workflows.presets.searchPlaceholder" }),
      "  rEpLy  ",
    );

    expect(screen.getByText(presetTitleMatcher("Reply Suggestions"))).toBeInTheDocument();
    expect(screen.queryByText("Translation")).not.toBeInTheDocument();
  });

  it("filters presets by description and category", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [
          preset({ preset_id: "ui/reply", description: "Suggest replies to messages" }),
          preset({
            preset_id: "before_stream_start/translate",
            category: "before_stream_start",
            name: "Translate",
            description: "Translate incoming text",
          }),
        ],
      },
      isLoading: false,
      isError: false,
    });

    renderDialog();
    const search = screen.getByRole("textbox", { name: "chat.parameters.workflows.presets.searchPlaceholder" });
    await user.type(search, "messages");
    expect(screen.getByText("Reply Suggestions")).toBeInTheDocument();
    expect(screen.queryByText("Translate")).not.toBeInTheDocument();

    await user.clear(search);
    await user.type(search, "before_stream_start");
    expect(screen.getByText("Translate")).toBeInTheDocument();
    expect(screen.queryByText("Reply Suggestions")).not.toBeInTheDocument();
  });

  it("matches all whitespace-separated terms across preset fields and highlights each match", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [
          preset({
            preset_id: "ui/reply",
            name: "Quick Reply",
            description: "Send messages now",
          }),
          preset({
            preset_id: "ui/response",
            name: "Quick Response",
            description: "Respond fast",
          }),
        ],
      },
      isLoading: false,
      isError: false,
    });

    renderDialog();
    const search = screen.getByRole("textbox", { name: "chat.parameters.workflows.presets.searchPlaceholder" });
    await user.type(search, "quick messages");

    expect(screen.getByText(presetTitleMatcher("Quick Reply"))).toBeInTheDocument();
    expect(screen.queryByText(presetTitleMatcher("Quick Response"))).not.toBeInTheDocument();
    expect(screen.getByText("Quick").tagName).toBe("MARK");
    expect(screen.getByText("messages").tagName).toBe("MARK");
  });

  it("keeps only categories with matching presets and shows a distinct no-results state", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [
          preset({ preset_id: "ui/reply", category: "ui", name: "Reply Suggestions" }),
          preset({ preset_id: "before_stream_start/translate", category: "before_stream_start", name: "Translate" }),
        ],
      },
      isLoading: false,
      isError: false,
    });

    renderDialog();
    const search = screen.getByRole("textbox", { name: "chat.parameters.workflows.presets.searchPlaceholder" });
    await user.type(search, "translate");

    expect(screen.getByText("before_stream_start")).toBeInTheDocument();
    expect(screen.queryByText("ui")).not.toBeInTheDocument();
    expect(screen.queryByText("Reply Suggestions")).not.toBeInTheDocument();

    await user.clear(search);
    await user.type(search, "no matching preset");
    expect(screen.getByText("chat.parameters.workflows.presets.noSearchResults")).toBeInTheDocument();
    expect(screen.queryByText("chat.parameters.workflows.presets.empty")).not.toBeInTheDocument();
  });

  it("clears search when the clear button is used and when the dialog closes", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset()] },
      isLoading: false,
      isError: false,
    });
    const view = renderDialog();
    const search = screen.getByRole("textbox", { name: "chat.parameters.workflows.presets.searchPlaceholder" });
    await user.type(search, "no match");
    await user.click(screen.getByRole("button", { name: "common.actions.clearSearch" }));
    expect(screen.getByText("Reply Suggestions")).toBeInTheDocument();

    await user.type(search, "no match");
    view.rerender(
      <WorkflowPresetDialog
        open={false}
        onOpenChange={vi.fn()}
        onImported={vi.fn()}
        workflows={[]}
        updatingWorkflowId={null}
        canManage
        onUpdatePreset={vi.fn()}
      />,
    );
    view.rerender(
      <WorkflowPresetDialog
        open
        onOpenChange={vi.fn()}
        onImported={vi.fn()}
        workflows={[]}
        updatingWorkflowId={null}
        canManage
        onUpdatePreset={vi.fn()}
      />,
    );

    expect(screen.getByText("Reply Suggestions")).toBeInTheDocument();
  });

  it("renders presets grouped by category", () => {
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [
          preset({ preset_id: "ui/reply", category: "ui", name: "Reply Suggestions" }),
          preset({ preset_id: "before_stream_start/translate", category: "before_stream_start", name: "Translate" }),
        ],
      },
      isLoading: false,
      isError: false,
    });

    renderDialog();

    expect(screen.getByText("Reply Suggestions")).toBeInTheDocument();
    expect(screen.getByText("Translate")).toBeInTheDocument();
    // The test translation stub falls back to the raw category string.
    expect(screen.getByText("ui")).toBeInTheDocument();
    expect(screen.getByText("before_stream_start")).toBeInTheDocument();
  });

  it("renders preset description when present", () => {
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset({ description: "Suggest replies" })] },
      isLoading: false,
      isError: false,
    });

    renderDialog();

    expect(screen.getByText("Suggest replies")).toBeInTheDocument();
  });

  it("does not render description element when description is null", () => {
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset({ description: null })] },
      isLoading: false,
      isError: false,
    });

    renderDialog();

    expect(screen.queryByText("Suggest replies")).not.toBeInTheDocument();
  });

  it("calls mutate with preset_id when Add button is clicked", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset()] },
      isLoading: false,
      isError: false,
    });

    renderDialog();

    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importButton" }));

    expect(mockMutate).toHaveBeenCalledWith("ui/reply", expect.objectContaining({ onError: expect.any(Function) }));
  });

  it("shows importing label on the button for the preset being imported", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: {
        presets: [preset({ preset_id: "ui/reply", name: "Reply" }), preset({ preset_id: "ui/other", name: "Other" })],
      },
      isLoading: false,
      isError: false,
    });
    mockMutate.mockImplementation((_id: string) => {
      // do not call onSuccess yet — simulate pending state
    });

    renderDialog();

    const buttons = screen.getAllByRole("button", { name: "chat.parameters.workflows.presets.importButton" });
    await user.click(buttons[0]);

    expect(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importing" })).toBeInTheDocument();
    // second preset's button stays as "Add"
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importButton" })).toBeInTheDocument();
  });

  it("resets importingId and calls onImported after successful import", async () => {
    const onImported = vi.fn();
    let capturedOnSuccess: (() => void) | undefined;
    mockUseImportWorkflowPreset.mockImplementation((cb: () => void) => {
      capturedOnSuccess = cb;
      return { mutate: mockMutate };
    });
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset()] },
      isLoading: false,
      isError: false,
    });

    renderDialog({ onImported });

    capturedOnSuccess?.();

    await waitFor(() => {
      expect(onImported).toHaveBeenCalledOnce();
    });
  });

  it("resets importingId on error via onError callback", async () => {
    const user = userEvent.setup();
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset()] },
      isLoading: false,
      isError: false,
    });
    let capturedOnError: (() => void) | undefined;
    mockMutate.mockImplementation((_id: string, options: { onError: () => void }) => {
      capturedOnError = options.onError;
    });

    renderDialog();

    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importButton" }));
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importing" })).toBeInTheDocument();

    await act(async () => {
      capturedOnError?.();
    });

    expect(screen.getByRole("button", { name: "chat.parameters.workflows.presets.importButton" })).toBeInTheDocument();
  });

  it("shows preset update information and actions inline without opening details", async () => {
    const user = userEvent.setup();
    const presetId = buildWorkflowPresetId("ui/reply");
    const workflow = (id: string, version: string): WorkflowDefinition => ({
      id: buildWorkflowId(id),
      name: `Installed ${id}`,
      description: null,
      schema_version: 4,
      enabled: true,
      events: [],
      preset_origin: {
        preset_id: presetId,
        version,
        source_fingerprint: "fingerprint",
      },
    });
    const oldInstallation = workflow("workflow-old", "1");
    const currentInstallation = workflow("workflow-new", "2");
    const onUpdatePreset = vi.fn();
    mockUseWorkflowPresets.mockReturnValue({
      data: { presets: [preset({ preset_id: presetId })] },
      isLoading: false,
      isError: false,
    });

    render(
      <WorkflowPresetDialog
        open
        onOpenChange={vi.fn()}
        onImported={vi.fn()}
        workflows={[oldInstallation, currentInstallation]}
        updatingWorkflowId={null}
        canManage
        onUpdatePreset={onUpdatePreset}
      />,
    );

    expect(screen.getByText("chat.parameters.workflows.presets.updateAvailable")).toBeInTheDocument();
    expect(screen.getByText("v2")).toBeInTheDocument();
    expect(screen.getByText("v1")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "chat.parameters.workflows.presets.updateWorkflow" })).toHaveLength(1);
    expect(
      screen.queryByRole("button", { name: "chat.parameters.workflows.presets.importButton" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.presets.updateWorkflow" }));
    expect(onUpdatePreset).toHaveBeenCalledWith(oldInstallation, expect.objectContaining({ preset_id: presetId }));
  });
});
