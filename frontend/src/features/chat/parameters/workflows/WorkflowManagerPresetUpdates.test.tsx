import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildErrorId, buildWorkflowId, buildWorkflowPresetId } from "@/test/utils/semantic-type-builders";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import { BackendResponseError } from "@/types/errors";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { WorkflowManager } from "./WorkflowManager";

const { usePresetsMock, useUpdateMock, errorHandlerMock } = vi.hoisted(() => ({
  usePresetsMock: vi.fn(),
  useUpdateMock: vi.fn(),
  errorHandlerMock: vi.fn(),
}));

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({ useApiErrorHandler: () => ({ handleError: errorHandlerMock }) }));
vi.mock("@/hooks/api/useWorkflowPresets", () => ({
  useWorkflowPresets: (...args: unknown[]) => usePresetsMock(...args),
  useUpdateWorkflowPreset: (...args: unknown[]) => useUpdateMock(...args),
}));
vi.mock("@/lib/downloadFile", () => ({ downloadBlob: vi.fn() }));
vi.mock("./WorkflowManagerToolbar", () => ({ WorkflowManagerToolbar: () => null }));
vi.mock("./WorkflowPresetDialog", () => ({ WorkflowPresetDialog: () => null }));
vi.mock("./WorkflowEditorDialog", () => ({ WorkflowEditorDialog: () => null }));
vi.mock("./WorkflowDeleteDialog", () => ({ WorkflowDeleteDialog: () => null }));
vi.mock("./WorkflowManagerInvalidCard", () => ({ WorkflowManagerInvalidCard: () => null }));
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

const presetId = buildWorkflowPresetId("ui/reply");
const installedPreset = {
  preset_id: presetId,
  version: "2",
  update_note: "Preset changes",
  category: "ui",
  name: "Reply",
  description: null,
};
const workflow = (id: string, version: string): WorkflowDefinition => ({
  id: buildWorkflowId(id),
  name: id,
  schema_version: 4,
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  preset_origin: { preset_id: presetId, version, source_fingerprint: `fingerprint-${version}` },
});

describe("WorkflowManager preset updates", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePresetsMock.mockReturnValue({ data: { presets: [installedPreset] } });
  });

  it("gates catalog metadata while the workflow tab is inactive", () => {
    useUpdateMock.mockReturnValue({ mutateAsync: vi.fn() });

    render(<WorkflowManager data={{ workflows: [] }} canManage={false} workflowTabActive={false} />);

    expect(usePresetsMock).toHaveBeenCalledWith({ enabled: false });
  });

  it("updates only the outdated card and confirms replacement of local edits", async () => {
    const user = userEvent.setup();
    const oldWorkflow = workflow("workflow-old", "1");
    const currentWorkflow = workflow("workflow-current", "2");
    const mutateAsync = vi
      .fn()
      .mockRejectedValueOnce(
        new BackendResponseError({
          detail: "edited",
          error_id: buildErrorId(),
          error_code: SERVER_ERROR_CODE.WORKFLOW_PRESET_UPDATE_CONFLICT,
          category: "server",
          workflow_error_policy: null,
          context: { current_fingerprint: "edited-content-fingerprint" },
        }),
      )
      .mockResolvedValueOnce({ workflow: oldWorkflow });
    useUpdateMock.mockReturnValue({ mutateAsync });

    render(
      <WorkflowManager
        data={{ workflows: [oldWorkflow, currentWorkflow] }}
        canManage
        actions={{
          onCreateWorkflow: vi.fn(),
          onUpdateWorkflow: vi.fn(),
          onDeleteWorkflow: vi.fn(),
          onSetWorkflowEnabled: vi.fn(),
          getWorkflowRevision: (id) => (id === oldWorkflow.id ? "revision-old" : "revision-current"),
        }}
      />,
    );

    expect(screen.getByText("chat.parameters.workflows.presets.latestVersion")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "chat.parameters.workflows.presets.updateWorkflow" })).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.presets.updateWorkflow" }));
    await screen.findByText("chat.parameters.workflows.presets.replaceTitle");
    expect(mutateAsync).toHaveBeenCalledTimes(1);
    expect(mutateAsync.mock.calls[0][0]).toEqual({
      preset_id: presetId,
      workflow_id: oldWorkflow.id,
      expected_updated_at: "revision-old",
    });

    await user.click(screen.getByRole("button", { name: "confirm-replace" }));
    await waitFor(() => expect(mutateAsync).toHaveBeenCalledTimes(2));
    expect(mutateAsync.mock.calls[1][0]).toEqual({
      preset_id: presetId,
      workflow_id: oldWorkflow.id,
      expected_updated_at: "revision-old",
      confirmed_fingerprint: "edited-content-fingerprint",
    });
  });
});
