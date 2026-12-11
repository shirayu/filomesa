import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { WorkflowEditorDialog } from "./WorkflowEditorDialog";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => {
      if (params) {
        return `${key}:${JSON.stringify(params)}`;
      }
      return key;
    },
  }),
}));

const mockHandleError = vi.fn();
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
  }),
}));

const SAMPLE_WORKFLOW: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Dialog Test Workflow",
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
};

const SAMPLE_INVALID_WORKFLOW: InvalidWorkflowRecord = {
  id: buildWorkflowId("00000000-0000-4000-8000-0000000000ff"),
  enabled: false,
  error_code: "error.validation.fieldInvalid",
  reason: "Stored workflow payload is invalid",
  raw_workflow_json: "{invalid json",
};

describe("WorkflowEditorDialog", () => {
  const noopAsync = vi.fn(async () => {});

  beforeEach(() => {
    vi.clearAllMocks();
    // Spy on URL methods used by handleExport without replacing the URL constructor
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock-url");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders with new workflow title when initial is null", () => {
    render(<WorkflowEditorDialog open={true} initial={null} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.newTitle")).toBeInTheDocument();
  });

  it("renders with edit workflow title when initial is provided", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.editTitle")).toBeInTheDocument();
  });

  it("shows workflow mini62 id with UUID in form mode", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    const mini62 = toWorkflowMini62IdForDisplay(SAMPLE_WORKFLOW.id);
    expect(screen.getByText(`${mini62} (${SAMPLE_WORKFLOW.id})`)).toBeInTheDocument();
  });

  it("renders trigger field in form mode", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.triggerLabel")).toBeInTheDocument();
  });

  it("calls onSave with input when save button is clicked", async () => {
    const onSave = vi.fn(async () => {});

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={onSave} onClose={vi.fn()} />);

    fireEvent.click(screen.getByTestId("save-workflow-button"));
    await waitFor(() => {
      expect(onSave).toHaveBeenCalledOnce();
    });
  });

  it("calls onClose directly when not dirty", async () => {
    const onClose = vi.fn();

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={onClose} />);

    fireEvent.click(screen.getByTestId("cancel-workflow-button"));
    await waitFor(() => {
      expect(onClose).toHaveBeenCalledOnce();
    });
  });

  it("shows unsaved changes dialog when dirty and closing", async () => {
    const onClose = vi.fn();

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={onClose} />);

    // Make the form dirty by changing name
    const nameInput = screen.getAllByRole("textbox")[0];
    fireEvent.change(nameInput, { target: { value: "Changed Name" } });

    fireEvent.click(screen.getByTestId("cancel-workflow-button"));

    await waitFor(() => {
      expect(screen.getByText("chat.parameters.workflows.dialog.unsavedTitle")).toBeInTheDocument();
    });

    expect(onClose).not.toHaveBeenCalled();
  });

  it("calls onClose after discard in unsaved dialog", async () => {
    const onClose = vi.fn();

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={onClose} />);

    // Make dirty
    const nameInput = screen.getAllByRole("textbox")[0];
    fireEvent.change(nameInput, { target: { value: "Changed Name" } });

    fireEvent.click(screen.getByTestId("cancel-workflow-button"));

    await waitFor(() => {
      expect(screen.getByText("chat.parameters.workflows.dialog.unsavedTitle")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("chat.parameters.workflows.dialog.unsavedDiscard"));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("renders delete button only when initial and onDelete are provided", () => {
    const { rerender } = render(
      <WorkflowEditorDialog open={true} initial={null} onSave={noopAsync} onClose={vi.fn()} />,
    );

    expect(screen.queryByTestId("delete-workflow-button")).not.toBeInTheDocument();

    rerender(
      <WorkflowEditorDialog
        open={true}
        initial={SAMPLE_WORKFLOW}
        onSave={noopAsync}
        onDelete={vi.fn(async () => {})}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByTestId("delete-workflow-button")).toBeInTheDocument();
  });

  it("opens delete confirmation and calls onDelete", async () => {
    const onDelete = vi.fn(async () => {});

    render(
      <WorkflowEditorDialog
        open={true}
        initial={SAMPLE_WORKFLOW}
        onSave={noopAsync}
        onDelete={onDelete}
        onClose={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByTestId("delete-workflow-button"));

    await waitFor(() => {
      expect(screen.getByText("chat.parameters.workflows.dialog.deleteConfirmTitle")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("chat.parameters.workflows.dialog.deleteConfirmAction"));

    await waitFor(() => {
      expect(onDelete).toHaveBeenCalledWith(SAMPLE_WORKFLOW.id);
    });
  });

  it("opens delete confirmation for invalid workflow and calls onDelete", async () => {
    const onDelete = vi.fn(async () => {});

    render(
      <WorkflowEditorDialog
        open={true}
        initial={null}
        initialInvalid={SAMPLE_INVALID_WORKFLOW}
        onSave={noopAsync}
        onDelete={onDelete}
        onClose={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByTestId("delete-workflow-button"));

    await waitFor(() => {
      expect(screen.getByText("chat.parameters.workflows.dialog.deleteConfirmTitle")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("chat.parameters.workflows.dialog.deleteConfirmAction"));

    await waitFor(() => {
      expect(onDelete).toHaveBeenCalledWith(SAMPLE_INVALID_WORKFLOW.id);
    });
  });

  it("renders export and import buttons", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByTestId("export-workflow-button")).toBeInTheDocument();
    expect(screen.getByTestId("import-workflow-button")).toBeInTheDocument();
  });

  it("keeps editor commands, tabs, and footer actions reachable on compact input", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByTestId("export-workflow-button")).toHaveClass("touch-target", "size-11");
    expect(screen.getByTestId("import-workflow-button")).toHaveClass("touch-target", "size-11");
    expect(screen.getByRole("tablist")).toHaveClass("overflow-x-auto", "flex-nowrap");
    expect(screen.getByRole("tab", { name: "chat.parameters.workflows.dialog.uiModeTab" })).toHaveClass("touch-target");
    expect(screen.getByTestId("cancel-workflow-button")).toHaveClass("touch-target");
    expect(screen.getByTestId("save-workflow-button")).toHaveClass("touch-target");
  });

  it("does not show export tooltip immediately on open", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.queryByText("chat.parameters.workflows.dialog.exportWorkflow")).not.toBeInTheDocument();
  });

  it("moves focus into the dialog on open", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.editTitle")).toHaveFocus();
  });

  it("renders JSON tab trigger", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    // JSON tab trigger should be present
    expect(screen.getByText("chat.parameters.workflows.dialog.jsonModeTab")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.uiModeTab")).toBeInTheDocument();
  });

  // --- invalid workflow ---

  it("shows load-failed alert and starts on JSON tab when initialInvalid is provided", () => {
    render(
      <WorkflowEditorDialog
        open={true}
        initial={null}
        initialInvalid={SAMPLE_INVALID_WORKFLOW}
        onSave={noopAsync}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText("chat.parameters.workflows.invalid.loadFailedTitle")).toBeInTheDocument();
    expect(screen.getByText(SAMPLE_INVALID_WORKFLOW.reason)).toBeInTheDocument();
  });

  it("disables the form tab when initialInvalid is provided", () => {
    render(
      <WorkflowEditorDialog
        open={true}
        initial={null}
        initialInvalid={SAMPLE_INVALID_WORKFLOW}
        onSave={noopAsync}
        onClose={vi.fn()}
      />,
    );

    const formTab = screen.getByText("chat.parameters.workflows.dialog.uiModeTab").closest("[role='tab']");
    expect(formTab).toHaveAttribute("data-disabled");
  });

  // --- export ---

  it("export from form tab creates a Blob URL and triggers download", async () => {
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    fireEvent.click(screen.getByTestId("export-workflow-button"));

    await waitFor(() => {
      expect(URL.createObjectURL).toHaveBeenCalledOnce();
      expect(clickSpy).toHaveBeenCalledOnce();
      expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:mock-url");
    });

    clickSpy.mockRestore();
  });

  it("export from JSON tab creates a Blob URL and triggers download", async () => {
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    // Switch to JSON tab
    fireEvent.click(screen.getByText("chat.parameters.workflows.dialog.jsonModeTab"));
    fireEvent.click(screen.getByTestId("export-workflow-button"));

    await waitFor(() => {
      expect(URL.createObjectURL).toHaveBeenCalledOnce();
      expect(clickSpy).toHaveBeenCalledOnce();
    });

    clickSpy.mockRestore();
  });

  it("import button click triggers the hidden file input", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    const fileInput = screen.getByTestId<HTMLInputElement>("import-workflow-file-input");
    const clickSpy = vi.spyOn(fileInput, "click").mockImplementation(() => {});

    fireEvent.click(screen.getByTestId("import-workflow-button"));

    expect(clickSpy).toHaveBeenCalledOnce();
  });

  it("file input accepts only application/json", () => {
    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    const fileInput = screen.getByTestId<HTMLInputElement>("import-workflow-file-input");
    expect(fileInput.accept).toBe("application/json");
  });

  // --- import via handleImportFile delegation ---

  // Shared helper: returns a FileReader mock that synchronously fires onload with `result`
  const makeReaderMock = (result: string) => {
    const OriginalFileReader = globalThis.FileReader;
    return class MockFileReader extends OriginalFileReader {
      override readAsText(_file: Blob): void {
        Object.defineProperty(this, "result", { configurable: true, value: result });
        this.dispatchEvent(new ProgressEvent("load"));
      }
    };
  };

  it("importing a valid JSON file calls handleImportFile and switches to form tab", async () => {
    const validJson = JSON.stringify({
      schema_version: 4,
      id: "00000000-0000-4000-8000-000000000002",
      name: "Imported",
      enabled: true,
      events: [
        {
          id: "before-stream-start",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
      ],
      execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
      on_error: "continue",
    });

    vi.stubGlobal("FileReader", makeReaderMock(validJson));

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    const fileInput = screen.getByTestId<HTMLInputElement>("import-workflow-file-input");
    const file = new File([validJson], "workflow.json", { type: "application/json" });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      const formTrigger = screen.getByText("chat.parameters.workflows.dialog.uiModeTab").closest("[role='tab']");
      expect(formTrigger).toHaveAttribute("data-state", "active");
    });

    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("importing an invalid JSON file calls handleError", async () => {
    vi.stubGlobal("FileReader", makeReaderMock("{not: valid json!}"));

    render(<WorkflowEditorDialog open={true} initial={SAMPLE_WORKFLOW} onSave={noopAsync} onClose={vi.fn()} />);

    const fileInput = screen.getByTestId<HTMLInputElement>("import-workflow-file-input");
    const file = new File(["{not: valid json!}"], "workflow.json", { type: "application/json" });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(mockHandleError).toHaveBeenCalled();
    });
  });
});
