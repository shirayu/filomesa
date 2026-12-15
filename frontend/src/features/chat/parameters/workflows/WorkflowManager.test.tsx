import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { WorkflowManager } from "./WorkflowManager";

const { handleErrorMock, editorDialogMock, deleteDialogMock, downloadBlobMock } = vi.hoisted(() => ({
  handleErrorMock: vi.fn(),
  editorDialogMock: vi.fn<(props: EditorDialogProps) => void>(),
  deleteDialogMock: vi.fn(),
  downloadBlobMock: vi.fn(),
}));
const mockUseWorkflowPresets = vi.fn();
const mockUseUpdateWorkflowPreset = vi.fn();
vi.mock("@/hooks/useMediaQuery", () => ({ useMediaQuery: () => false }));
vi.mock("@/lib/downloadFile", () => ({ downloadBlob: downloadBlobMock }));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, _params?: Record<string, unknown>) => {
      if (key === "chat.parameters.workflows.invalid.badge") {
        return "Invalid";
      }
      return key;
    },
  }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: handleErrorMock,
  }),
}));
vi.mock("@/hooks/api/useWorkflowPresets", () => ({
  useWorkflowPresets: (...args: unknown[]) => mockUseWorkflowPresets(...args),
  useUpdateWorkflowPreset: (...args: unknown[]) => mockUseUpdateWorkflowPreset(...args),
}));
vi.mock("@/components/ui/intent-alert-dialog", () => ({
  IntentAlertDialog: (props: {
    state: { open: boolean; onOpenChange: (open: boolean) => void };
    content: { title: string };
    actions: { primary: { onClick: () => void } };
  }) =>
    props.state.open ? (
      <div>
        <p>{props.content.title}</p>
        <button type="button" onClick={props.actions.primary.onClick}>
          confirm-replace
        </button>
        <button type="button" onClick={() => props.state.onOpenChange(false)}>
          cancel-replace
        </button>
      </div>
    ) : null,
}));
interface EditorDialogProps {
  initial: WorkflowDefinition | null;
  initialInvalid: InvalidWorkflowRecord | null;
  onSave: (input: unknown) => Promise<void>;
  onDelete?: (workflowId: string) => Promise<void>;
}
interface DeleteDialogProps {
  open: boolean;
  workflowName: string;
  onConfirm: () => void;
  onOpenChange: (open: boolean) => void;
}
vi.mock("./WorkflowEditorDialog", () => ({
  WorkflowEditorDialog: (props: EditorDialogProps) => {
    editorDialogMock(props);
    return <div data-testid="workflow-editor-dialog" />;
  },
}));
vi.mock("./WorkflowPresetDialog", () => ({
  WorkflowPresetDialog: () => null,
}));
vi.mock("./WorkflowDeleteDialog", () => ({
  WorkflowDeleteDialog: (props: DeleteDialogProps) => {
    deleteDialogMock(props);
    return props.open ? (
      <>
        <button type="button" onClick={props.onConfirm}>
          confirm-delete-{props.workflowName}
        </button>
        <button type="button" onClick={() => props.onOpenChange(false)}>
          cancel-delete
        </button>
      </>
    ) : null;
  },
}));
const createWorkflow = (
  overrides: Partial<WorkflowDefinition> & { id: string; name?: string },
): WorkflowDefinition => ({
  ...overrides,
  schema_version: 4,
  name: overrides.name ?? `Workflow ${overrides.id}`,
  enabled: overrides.enabled ?? true,
  events: overrides.events ?? [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: overrides.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
});
const createInvalidWorkflow = (
  overrides: Partial<InvalidWorkflowRecord> & { id?: string } = {},
): InvalidWorkflowRecord => ({
  id: buildWorkflowId(overrides.id ?? "00000000-0000-4000-8000-0000000000ff"),
  enabled: overrides.enabled ?? false,
  error_code: overrides.error_code ?? "error.validation.fieldInvalid",
  reason: overrides.reason ?? "Stored workflow payload is invalid",
  raw_workflow_json: overrides.raw_workflow_json ?? "{invalid json",
  ...overrides,
});
const editableProps = () => ({
  canManage: true,
  onCreateWorkflow: vi.fn(async (input: unknown) => createInvalidPayload<WorkflowDefinition>(input)),
  onUpdateWorkflow: vi.fn(async (_workflowId: string, input: unknown) =>
    createInvalidPayload<WorkflowDefinition>(input),
  ),
  onDeleteWorkflow: vi.fn(async () => {}),
  onSetWorkflowEnabled: vi.fn(async (workflowId: string, enabled: boolean) =>
    createWorkflow({ id: buildWorkflowId(workflowId), enabled }),
  ),
});
type WorkflowManagerActions = NonNullable<React.ComponentProps<typeof WorkflowManager>["actions"]>;
type TestWorkflowManagerProps = {
  workflows?: readonly WorkflowDefinition[];
  invalidWorkflows?: readonly InvalidWorkflowRecord[];
  canManage?: boolean;
  onCreateWorkflow?: WorkflowManagerActions["onCreateWorkflow"];
  onUpdateWorkflow?: WorkflowManagerActions["onUpdateWorkflow"];
  onDeleteWorkflow?: WorkflowManagerActions["onDeleteWorkflow"];
  onSetWorkflowEnabled?: WorkflowManagerActions["onSetWorkflowEnabled"];
  onReloadWorkflows?: WorkflowManagerActions["onReloadWorkflows"];
  getWorkflowRevision?: WorkflowManagerActions["getWorkflowRevision"];
  workflowTabActive?: boolean;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
};
const toWorkflowManagerProps = (props: TestWorkflowManagerProps): React.ComponentProps<typeof WorkflowManager> => ({
  data: {
    workflows: props.workflows ?? [],
    invalidWorkflows: props.invalidWorkflows,
  },
  canManage: props.canManage ?? false,
  actions: {
    onCreateWorkflow: props.onCreateWorkflow,
    onUpdateWorkflow: props.onUpdateWorkflow,
    onDeleteWorkflow: props.onDeleteWorkflow,
    onSetWorkflowEnabled: props.onSetWorkflowEnabled,
    onReloadWorkflows: props.onReloadWorkflows ?? vi.fn(async () => {}),
    getWorkflowRevision: props.getWorkflowRevision,
  },
  workflowTabActive: props.workflowTabActive,
  onOverlayOpenChange: props.onOverlayOpenChange,
});
const TestWorkflowManager = (props: TestWorkflowManagerProps) => <WorkflowManager {...toWorkflowManagerProps(props)} />;
const getFileInput = (): HTMLInputElement => {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error("workflow file input not found");
  return input;
};
const openToolbarActions = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.moreActions" }));
};
const openWorkflowDetails = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.showDetails" }));
};
describe("WorkflowManager", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseWorkflowPresets.mockReturnValue({ data: undefined });
    mockUseUpdateWorkflowPreset.mockReturnValue({ mutateAsync: vi.fn() });
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });
  it("renders invalid workflow warning without hiding valid workflows", () => {
    const workflows = [
      createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Valid workflow" }),
    ];
    const invalidWorkflows = [createInvalidWorkflow()];
    render(<TestWorkflowManager workflows={workflows} invalidWorkflows={invalidWorkflows} canManage={false} />);
    expect(screen.getByText("Invalid")).toBeInTheDocument();
    expect(screen.getByText("Stored workflow payload is invalid")).toBeInTheDocument();
    expect(screen.getByText("Valid workflow")).toBeInTheDocument();
  });
  it("releases the overlay hold when the workflow manager unmounts", async () => {
    const user = userEvent.setup();
    const onOverlayOpenChange = vi.fn();
    const { unmount } = render(<TestWorkflowManager onOverlayOpenChange={onOverlayOpenChange} />);

    await openToolbarActions(user);
    expect(onOverlayOpenChange).toHaveBeenLastCalledWith("workflow-manager", true);

    unmount();

    expect(onOverlayOpenChange).toHaveBeenLastCalledWith("workflow-manager", false);
  });
  it("shows edit and delete actions for invalid workflows when management is enabled", async () => {
    const user = userEvent.setup();
    const invalidWorkflows = [createInvalidWorkflow()];
    render(<TestWorkflowManager workflows={[]} invalidWorkflows={invalidWorkflows} {...editableProps()} />);
    await openWorkflowDetails(user);
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.edit" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" })).toBeInTheDocument();
  });
  it("renders workflows by execution priority and id", () => {
    render(
      <TestWorkflowManager
        workflows={[
          createWorkflow({
            id: buildWorkflowId("00000000-0000-4000-8000-000000000003"),
            name: "priority 20",
            execution_priority: 20,
          }),
          createWorkflow({
            id: buildWorkflowId("00000000-0000-4000-8000-000000000002"),
            name: "same priority b",
            execution_priority: 10,
          }),
          createWorkflow({
            id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
            name: "same priority a",
            execution_priority: 10,
          }),
        ]}
        invalidWorkflows={[]}
        canManage={false}
      />,
    );
    expect(screen.getAllByText(/priority|same priority/u).map((node) => node.textContent)).toEqual([
      "same priority a",
      "same priority b",
      "priority 20",
    ]);
  });
  it("does not run create/import/export/delete/toggle when management is unavailable", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Locked" });
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} canManage={false} />);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.new" }));
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.showDetails" }));
    await user.click(screen.getByRole("switch", { name: "chat.parameters.workflows.toggleEnabled" }));
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    expect(editorDialogMock).not.toHaveBeenCalled();
    expect(handlers.onCreateWorkflow).not.toHaveBeenCalled();
    expect(handlers.onUpdateWorkflow).not.toHaveBeenCalled();
    expect(handlers.onDeleteWorkflow).not.toHaveBeenCalled();
    expect(handlers.onSetWorkflowEnabled).not.toHaveBeenCalled();
  });
  it("does not enable management when a required handler is missing", async () => {
    const user = userEvent.setup();
    const onSetWorkflowEnabled = vi.fn();
    render(
      <TestWorkflowManager
        workflows={[createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001") })]}
        invalidWorkflows={[]}
        canManage={true}
        onSetWorkflowEnabled={onSetWorkflowEnabled}
      />,
    );
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.new" }));
    await user.click(screen.getByRole("switch", { name: "chat.parameters.workflows.toggleEnabled" }));
    expect(editorDialogMock).not.toHaveBeenCalled();
    expect(onSetWorkflowEnabled).not.toHaveBeenCalled();
  });
  it("toggles workflow enabled and enables a single disabled event", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
      enabled: false,
      events: [
        {
          id: "event-1",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
          enabled: false,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
      ],
    });
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await user.click(screen.getByRole("switch", { name: "chat.parameters.workflows.toggleEnabled" }));
    await waitFor(() => {
      expect(handlers.onSetWorkflowEnabled).toHaveBeenCalledWith(workflow.id, true);
    });
    expect(handlers.onUpdateWorkflow).toHaveBeenCalledWith(
      workflow.id,
      expect.objectContaining({
        events: [expect.objectContaining({ id: "event-1", enabled: true })],
      }),
    );
  });
  it("toggles only the selected event", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
      events: [
        {
          id: "event-a",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
          enabled: true,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
        {
          id: "event-b",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED,
          enabled: false,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
      ],
    });
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await openWorkflowDetails(user);
    const eventSwitches = screen.getAllByRole("switch", { name: "chat.parameters.workflows.toggleEventEnabled" });
    await user.click(eventSwitches[1]);
    expect(handlers.onUpdateWorkflow).toHaveBeenCalledWith(
      workflow.id,
      expect.objectContaining({
        events: [
          expect.objectContaining({ id: "event-a", enabled: true }),
          expect.objectContaining({ id: "event-b", enabled: true }),
        ],
      }),
    );
  });
  it("reports event toggle update failures", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const updateError = new Error("event update failed");
    handlers.onUpdateWorkflow.mockRejectedValueOnce(updateError);
    const workflow = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
      events: [
        {
          id: "event-a",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
          enabled: true,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
        {
          id: "event-b",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED,
          enabled: false,
          steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
        },
      ],
    });
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await openWorkflowDetails(user);
    await user.click(screen.getAllByRole("switch", { name: "chat.parameters.workflows.toggleEventEnabled" })[1]);
    await waitFor(() => {
      expect(handleErrorMock).toHaveBeenCalledWith(updateError, "chat.parameters.workflows.updateFailed");
    });
  });
  it("saves new and existing workflows from the editor", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Editable" });
    const newInput = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000002"),
      name: "New workflow",
    });
    const updateInput = { ...workflow, name: "Updated workflow" };
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.new" }));
    await act(async () => {
      await editorDialogMock.mock.lastCall![0].onSave(newInput);
    });
    expect(handlers.onCreateWorkflow).toHaveBeenCalledWith(newInput);
    await openWorkflowDetails(user);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.edit" }));
    expect(editorDialogMock).toHaveBeenLastCalledWith(expect.objectContaining({ initial: workflow }));
    await act(async () => {
      await editorDialogMock.mock.lastCall![0].onSave(updateInput);
    });
    expect(handlers.onUpdateWorkflow).toHaveBeenCalledWith(workflow.id, updateInput);
  });
  it("deletes a valid workflow and supports closing the delete dialog", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
      name: "Delete me",
    });
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await openWorkflowDetails(user);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    expect(deleteDialogMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ open: true, workflowName: "Delete me" }),
    );
    await user.click(screen.getByRole("button", { name: "cancel-delete" }));
    expect(deleteDialogMock).toHaveBeenLastCalledWith(expect.objectContaining({ open: false }));
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    await user.click(screen.getByRole("button", { name: /confirm-delete-Delete me/u }));
    await waitFor(() => {
      expect(handlers.onDeleteWorkflow).toHaveBeenCalledWith(workflow.id);
    });
  });
  it("opens invalid workflow editor with initialInvalid and mini62 delete name", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const invalidWorkflow = createInvalidWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001") });
    render(<TestWorkflowManager workflows={[]} invalidWorkflows={[invalidWorkflow]} {...handlers} />);
    await openWorkflowDetails(user);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.edit" }));
    expect(editorDialogMock).toHaveBeenLastCalledWith(expect.objectContaining({ initialInvalid: invalidWorkflow }));
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    expect(deleteDialogMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ open: true, workflowName: "wf_1VgEh72lXvTXkH" }),
    );
  });
  it("exports workflows through a Blob URL and download anchor", async () => {
    const user = userEvent.setup();
    render(
      <TestWorkflowManager
        workflows={[createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Exported" })]}
        invalidWorkflows={[]}
        {...editableProps()}
      />,
    );
    await openToolbarActions(user);
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }));
    expect(downloadBlobMock).toHaveBeenCalledWith(expect.any(String), "workflows.json", "application/json");
  });
  it("opens the hidden import input from the import button", async () => {
    const user = userEvent.setup();
    render(<TestWorkflowManager workflows={[]} invalidWorkflows={[]} {...editableProps()} />);
    const input = getFileInput();
    const click = vi.spyOn(input, "click").mockImplementation(() => {});
    await openToolbarActions(user);
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.importWorkflow" }));
    expect(click).toHaveBeenCalled();
  });
  it("routes import to update for existing ids and create for new ids", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const existing = createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Existing" });
    const importedExisting = createWorkflow({ id: existing.id, name: "Updated existing" });
    const importedNew = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000002"),
      name: "Created new",
    });
    render(<TestWorkflowManager workflows={[existing]} invalidWorkflows={[]} {...handlers} />);
    const file = new File([JSON.stringify([importedExisting, importedNew])], "workflows.json", {
      type: "application/json",
    });
    const input = getFileInput();
    await user.upload(input, file);
    await waitFor(() => {
      expect(handlers.onUpdateWorkflow).toHaveBeenCalledWith(
        existing.id,
        expect.objectContaining({ name: "Updated existing" }),
      );
      expect(handlers.onCreateWorkflow).toHaveBeenCalledWith(expect.objectContaining({ name: "Created new" }));
    });
  });
  it("reports export, import, delete, and update failures", async () => {
    const user = userEvent.setup();
    const handlers = editableProps();
    const workflow = createWorkflow({
      id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
      name: "Failure target",
    });
    handlers.onSetWorkflowEnabled.mockRejectedValueOnce(new Error("update failed"));
    handlers.onDeleteWorkflow.mockRejectedValueOnce(new Error("delete failed"));
    render(<TestWorkflowManager workflows={[workflow]} invalidWorkflows={[]} {...handlers} />);
    await openWorkflowDetails(user);
    downloadBlobMock.mockImplementationOnce(() => {
      throw new Error("export failed");
    });
    await openToolbarActions(user);
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }));
    await user.click(screen.getByRole("switch", { name: "chat.parameters.workflows.toggleEnabled" }));
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    await user.click(screen.getByRole("button", { name: /confirm-delete/u }));
    const file = new File(["not json"], "workflows.json", { type: "application/json" });
    const input = getFileInput();
    await user.upload(input, file);
    await waitFor(() => {
      expect(handleErrorMock).toHaveBeenCalledWith(expect.any(Error), "chat.parameters.workflows.dialog.exportFailed");
      expect(handleErrorMock).toHaveBeenCalledWith(expect.any(Error), "chat.parameters.workflows.updateFailed");
      expect(handleErrorMock).toHaveBeenCalledWith(expect.any(Error), "chat.parameters.workflows.deleteFailed");
      expect(handleErrorMock).toHaveBeenCalledWith(expect.any(Error), "chat.parameters.workflows.dialog.importFailed");
    });
  });
});
