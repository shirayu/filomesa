import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { buildErrorId, buildWorkflowId, buildWorkflowPresetId } from "@/test/utils/semantic-type-builders";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import { BackendResponseError } from "@/types/errors";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { ParametersPanel, type ParametersPanelTabs } from "./ParametersPanel";

const { updatePresetMock, presetsQueryMock } = vi.hoisted(() => ({
  updatePresetMock: vi.fn(),
  presetsQueryMock: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params?.defaultValue !== undefined ? String(params.defaultValue) : key,
  }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: vi.fn(), handleSuccess: vi.fn() }),
}));
vi.mock("@/hooks/useMediaQuery", () => ({ useMediaQuery: () => false }));
vi.mock("@/features/chat/execution-history/WorkflowExecutionPanel", () => ({ WorkflowExecutionPanel: () => null }));
vi.mock("@/hooks/api/useWorkflowPresets", () => ({
  useWorkflowPresets: () => presetsQueryMock(),
  useImportWorkflowPreset: () => ({ mutate: vi.fn(), isPending: false }),
  useUpdateWorkflowPreset: () => ({ mutateAsync: updatePresetMock, isPending: false }),
}));

const EXPAND_DIALOG = "chat.parameters.workflows.debug.expandDialog";
const SHOW_DETAILS = "chat.parameters.workflows.showDetails";
const PANEL_STATE = "data-parameters-panel-state";

const workflowDefinition = (id: string, version: string | null): WorkflowDefinition => ({
  id: buildWorkflowId(id),
  name: `Workflow ${id}`,
  schema_version: 4,
  enabled: true,
  on_error: "continue",
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  ...(version === null
    ? {}
    : {
        preset_origin: {
          preset_id: buildWorkflowPresetId("ui/reply"),
          version,
          source_fingerprint: `fingerprint-${version}`,
        },
      }),
});

const invalidWorkflow: InvalidWorkflowRecord = {
  id: buildWorkflowId("00000000-0000-4000-8000-0000000000ff"),
  enabled: false,
  error_code: "error.validation.fieldInvalid",
  reason: "Stored workflow payload is invalid",
  raw_workflow_json: "{invalid json",
};

const errorLog: ActivityLogEntry = {
  kind: "error",
  id: "log-1",
  timestamp: "2026-01-01T00:00:01.000Z",
  source: "stream",
  message: "Overlay failure",
  errorName: "error.chat.general",
};

const tabs: ParametersPanelTabs = {
  workflow: {
    workflows: [workflowDefinition("00000000-0000-4000-8000-000000000001", "1")],
    invalidWorkflows: [invalidWorkflow],
    canManage: true,
    createWorkflow: vi.fn(),
    updateWorkflow: vi.fn(),
    deleteWorkflow: vi.fn(),
    setWorkflowEnabled: vi.fn(),
    getWorkflowRevision: () => "revision-1",
  },
  activity: { logs: [errorLog] },
};

const Harness = ({ defaultTab }: { defaultTab: "workflows" | "debug-log" }) => {
  const [isPeekOpen, setIsPeekOpen] = useState(true);
  return (
    <ParametersPanel
      isPinned={false}
      isPeekOpen={isPeekOpen}
      onPeekOpenChange={setIsPeekOpen}
      defaultTab={defaultTab}
      tabs={tabs}
    />
  );
};

const lastOf = (elements: HTMLElement[]): HTMLElement => {
  const last = elements.at(-1);
  if (!last) throw new Error("expected at least one element");
  return last;
};
const leavePanel = () =>
  fireEvent.pointerLeave(screen.getByTestId("chat-parameters-panel"), { relatedTarget: document.documentElement });
const returnToPanel = () => {
  const panel = screen.getByTestId("chat-parameters-panel");
  fireEvent.pointerEnter(panel, { relatedTarget: document.documentElement });
};
const expectPeekState = (state: "peek" | "rail") =>
  expect(screen.getByTestId("chat-parameters-panel")).toHaveAttribute(PANEL_STATE, state);

// user-event omits relatedTarget on pointerout, so React reports a panel pointerleave on every pointer move between
// two elements inside the panel. Sequential in-panel clicks therefore use fireEvent.click to avoid that artifact.
type OverlayCase = {
  name: string;
  tab: "workflows" | "debug-log";
  open: (user: UserEvent) => Promise<void>;
  isVisible: () => HTMLElement | null;
  close: (user: UserEvent) => Promise<void>;
};

const pressEscape = async (user: UserEvent) => {
  await user.keyboard("{Escape}");
};

const overlayCases: OverlayCase[] = [
  {
    name: "workflow editor dialog",
    tab: "workflows",
    open: async (user) => {
      await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.new" }));
    },
    isVisible: () => screen.queryByTestId("cancel-workflow-button"),
    close: async (user) => {
      await user.click(screen.getByTestId("cancel-workflow-button"));
    },
  },
  {
    name: "workflow preset dialog",
    tab: "workflows",
    open: async (user) => {
      await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.presets.button" }));
    },
    isVisible: () => screen.queryByRole("dialog"),
    close: pressEscape,
  },
  {
    name: "workflow delete confirmation dialog",
    tab: "workflows",
    open: async () => {
      fireEvent.click((await screen.findAllByRole("button", { name: SHOW_DETAILS }))[0]);
      fireEvent.click(await screen.findByRole("button", { name: "chat.parameters.workflows.dialog.delete" }));
    },
    isVisible: () => screen.queryByRole("alertdialog") ?? screen.queryByRole("dialog"),
    close: pressEscape,
  },
  {
    name: "workflow preset update confirmation dialog",
    tab: "workflows",
    open: async () => {
      updatePresetMock.mockRejectedValueOnce(
        new BackendResponseError({
          detail: "edited",
          error_id: buildErrorId(),
          error_code: SERVER_ERROR_CODE.WORKFLOW_PRESET_UPDATE_CONFLICT,
          category: "server",
          workflow_error_policy: null,
          context: { current_fingerprint: "edited-content-fingerprint" },
        }),
      );
      await screen.findByRole("button", { name: "chat.parameters.workflows.presets.button" });
      fireEvent.click(lastOf(await screen.findAllByRole("button", { name: SHOW_DETAILS })));
      fireEvent.click(await screen.findByRole("button", { name: "chat.parameters.workflows.presets.updateWorkflow" }));
      await screen.findByText("chat.parameters.workflows.presets.replaceTitle");
    },
    isVisible: () => screen.queryByText("chat.parameters.workflows.presets.replaceTitle"),
    close: pressEscape,
  },
  {
    name: "activity log expanded dialog",
    tab: "debug-log",
    open: async (user) => {
      await user.click((await screen.findAllByLabelText("chat.parameters.workflows.debug.expandDialog"))[0]);
    },
    isVisible: () => screen.queryByText("chat.parameters.workflows.debug.title"),
    close: pressEscape,
  },
];

describe("ParametersPanel overlay lifetime with real sidebar owners", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    presetsQueryMock.mockReturnValue({
      data: {
        presets: [
          {
            preset_id: buildWorkflowPresetId("ui/reply"),
            version: "2",
            update_note: "note",
            category: "ui",
            name: "Reply",
            description: null,
          },
        ],
      },
      isLoading: false,
      isError: false,
    });
  });

  describe.each(overlayCases)("$name", ({ tab, open, isVisible, close }) => {
    it("stays open while the pointer leaves, then closes the peek when the overlay closes", async () => {
      const user = userEvent.setup();
      render(<Harness defaultTab={tab} />);
      await open(user);
      expect(isVisible()).not.toBeNull();

      leavePanel();

      expectPeekState("peek");
      expect(isVisible()).not.toBeNull();

      await close(user);

      await waitFor(() => expectPeekState("rail"));
    });

    it("keeps the peek open when the pointer returned before the overlay closes", async () => {
      const user = userEvent.setup();
      render(<Harness defaultTab={tab} />);
      await open(user);

      leavePanel();
      returnToPanel();
      await close(user);

      await waitFor(() => expect(isVisible()).toBeNull());
      expectPeekState("peek");
    });

    it("keeps the peek open when the overlay closes without any pointer leave", async () => {
      const user = userEvent.setup();
      render(<Harness defaultTab={tab} />);
      await open(user);

      await close(user);

      await waitFor(() => expect(isVisible()).toBeNull());
      expectPeekState("peek");
    });
  });

  it("keeps the peek open through the editor to unsaved-changes dialog transition", async () => {
    const user = userEvent.setup();
    render(<Harness defaultTab="workflows" />);
    await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.new" }));
    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "Changed Name" } });

    leavePanel();
    await user.click(screen.getByTestId("cancel-workflow-button"));
    await screen.findByText("chat.parameters.workflows.dialog.unsavedTitle");

    expectPeekState("peek");

    await user.click(screen.getByText("chat.parameters.workflows.dialog.unsavedDiscard"));

    await waitFor(() => expectPeekState("rail"));
  });

  it("holds the peek for the inline log item dialog", async () => {
    const user = userEvent.setup();
    render(<Harness defaultTab="debug-log" />);

    const [, itemExpand] = await screen.findAllByLabelText(EXPAND_DIALOG);
    await user.click(itemExpand);
    leavePanel();
    expectPeekState("peek");
    await pressEscape(user);

    await waitFor(() => expectPeekState("rail"));
  });

  it("holds the peek until the expanded dialog and its nested item dialog are both closed", async () => {
    const user = userEvent.setup();
    render(<Harness defaultTab="debug-log" />);

    await user.click((await screen.findAllByLabelText(EXPAND_DIALOG))[0]);
    await screen.findByText("chat.parameters.workflows.debug.title");
    await user.click(lastOf(screen.getAllByLabelText(EXPAND_DIALOG)));
    leavePanel();
    await pressEscape(user);
    expectPeekState("peek");
    await pressEscape(user);

    await waitFor(() => expectPeekState("rail"));
  });
});
