import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { WorkflowEditorDialog } from "./WorkflowEditorDialog";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const ALIASES_LABEL = "chat.parameters.workflows.dialog.composerModelIdAliases";
const INPUTS_LABEL = "chat.parameters.workflows.dialog.inputDeclarations";

const WORKFLOW: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Draft Test Workflow",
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

const OTHER_WORKFLOW: WorkflowDefinition = {
  ...WORKFLOW,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000002"),
  name: "Other Workflow",
};

const renderEditor = () => {
  const onSave = vi.fn(async (_input: unknown) => {});
  const onClose = vi.fn();
  const editor = (initial: WorkflowDefinition) => (
    <WorkflowEditorDialog open={true} initial={initial} onSave={onSave} onClose={onClose} />
  );
  const { rerender } = render(editor(WORKFLOW));
  return { onSave, switchTo: (initial: WorkflowDefinition) => rerender(editor(initial)) };
};

describe("WorkflowEditorDialog input drafts", () => {
  beforeEach(() => vi.clearAllMocks());

  it("accepts a second model ID typed on a new line", async () => {
    const user = userEvent.setup();
    const { onSave } = renderEditor();
    const aliases = screen.getByLabelText(ALIASES_LABEL);

    await user.click(aliases);
    await user.keyboard("abc{Enter}def");

    expect(aliases).toHaveValue("abc\ndef");
    expect(aliases).toHaveFocus();
    await user.click(screen.getByTestId("save-workflow-button"));
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith(
        expect.objectContaining({ composer_visibility: { model_id_contains: ["abc", "def"] } }),
      ),
    );
  });

  it("keeps the inputs JSON exactly as typed once it becomes valid", async () => {
    const user = userEvent.setup();
    const { onSave } = renderEditor();
    const inputs = screen.getByLabelText(INPUTS_LABEL);
    const typed = '{"topic":{"type":"text","label":"Topic","default":"","max_length":100}}';

    await user.clear(inputs);
    await user.click(inputs);
    await user.paste(typed);

    expect(inputs).toHaveValue(typed);
    expect(inputs).toHaveFocus();
    await user.click(screen.getByTestId("save-workflow-button"));
    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith(
        expect.objectContaining({ inputs: { topic: { type: "text", label: "Topic", default: "", max_length: 100 } } }),
      ),
    );
  });

  it("replaces drafts when another workflow is loaded", () => {
    const { switchTo } = renderEditor();
    fireEvent.change(screen.getByLabelText(ALIASES_LABEL), { target: { value: "abc" } });

    switchTo({ ...OTHER_WORKFLOW, composer_visibility: { model_id_contains: ["llama", "qwen"] } });

    expect(screen.getByLabelText(ALIASES_LABEL)).toHaveValue("llama\nqwen");
  });

  it("discards an invalid inputs draft when another workflow without inputs is loaded", () => {
    const { switchTo } = renderEditor();
    fireEvent.change(screen.getByLabelText(INPUTS_LABEL), { target: { value: "{" } });
    expect(screen.getByLabelText(INPUTS_LABEL)).toHaveAttribute("aria-invalid", "true");

    switchTo(OTHER_WORKFLOW);

    expect(screen.getByLabelText(INPUTS_LABEL)).toHaveValue("{}");
    expect(screen.getByLabelText(INPUTS_LABEL)).toHaveAttribute("aria-invalid", "false");
  });
});
