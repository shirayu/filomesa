import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { StepParamsEditor } from "./StepParamsEditor";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

vi.mock("virtua", async () => import("@/test/mocks/virtua"));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({
    availableModels: [
      { id: "gpt-4o-mini", name: "GPT-4o mini", created: 0, object: "model", owned_by: "" },
      { id: "workflow-model", name: null, created: 0, object: "model", owned_by: "" },
    ],
    isLoadingModels: false,
    runningModels: new Set(["gpt-4o-mini"]),
  }),
}));

vi.mock("@/hooks/useModelPreferences", () => ({
  useModelPreferences: () => ({
    getModelPreference: () => null,
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      model_label_definitions: null,
    },
  }),
}));

vi.mock("@/features/chat/components/layout/useModelSelectorState", () => ({
  useModelSelectorState: ({
    sortedModels,
    onSelectModel,
  }: {
    sortedModels: Array<{ id: string }>;
    onSelectModel: (modelId: string) => void;
  }) => ({
    isModelSelectOpen: true,
    modelFilter: "",
    setModelFilter: vi.fn(),
    effectiveSettings: {
      groupingMode: "none",
      contextWindowOverrides: [],
    },
    displayedModels: sortedModels,
    filteredModels: sortedModels,
    modelGroups: [{ key: "", label: "", models: sortedModels }],
    hasVisibleMatches: sortedModels.length > 0,
    modelFilterInputRef: { current: null },
    desktopSelectTriggerRef: { current: null },
    collapsedGroups: new Set<string>(),
    handleToggleGroup: vi.fn(),
    stopModelFilterKeyPropagation: vi.fn(),
    handleModelValueChange: onSelectModel,
    handleSelectOpenChange: vi.fn(),
  }),
}));

describe("StepParamsEditor", () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: query.includes("min-width: 768px"),
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
  });

  it("renders transform.text form", () => {
    render(
      <StepParamsEditor
        type={WORKFLOW_STEP_TYPE.TRANSFORM_TEXT}
        paramsJson='{"input":"hello","operations":[]}'
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByText("chat.parameters.workflows.dialog.transformTextInput")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.transformTextOperations")).toBeInTheDocument();
  });

  it("renders set.request_context form", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.SET_REQUEST_CONTEXT} paramsJson="{}" onChange={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.requestContextRequestMessages")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.requestContextChatParams")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.requestContextChatPromptConfig")).toBeInTheDocument();
  });

  it("writes clear_on_action=false when show_interaction clear toggle is disabled", () => {
    const onChange = vi.fn();
    render(
      <StepParamsEditor
        type={WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION}
        paramsJson='{"interaction_id":"reply-suggestions","interaction_kind":"selection","component":"button_group","label":"Reply suggestions","options":[{"label":"A","value":"a"}]}'
        onChange={onChange}
      />,
    );

    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionId")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionKind")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionComponent")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionLabel")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionClearOnAction")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("switch"));

    expect(onChange).toHaveBeenCalledWith(
      JSON.stringify(
        {
          interaction_id: "reply-suggestions",
          interaction_kind: "selection",
          component: "button_group",
          label: "Reply suggestions",
          options: [{ label: "A", value: "a" }],
          clear_on_action: false,
        },
        null,
        2,
      ),
    );
  });

  it("renders extract.json_path form", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH} paramsJson="{}" onChange={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.extractJsonPathInput")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.extractJsonPathPath")).toBeInTheDocument();
  });

  it("renders guard.cooldown form", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.GUARD_COOLDOWN} paramsJson="{}" onChange={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.guardCooldownMs")).toBeInTheDocument();
  });

  it("renders notify.user form", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.NOTIFY_USER} paramsJson="{}" onChange={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.dialog.notifyUserLevel")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.notifyUserMessageTemplate")).toBeInTheDocument();
  });

  it("uses stop_workflow as llm_task fallback default when enabling fallback", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.RUN_LLM_TASK} paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("switch")[1]);

    expect(onChange).toHaveBeenCalledWith(JSON.stringify({ fallback: "stop_workflow" }, null, 2));
  });

  it("sets llm_task model to the current chat model reference", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.RUN_LLM_TASK} paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getByRole("button", { name: /llmTaskUseCurrentModel/ }));

    expect(onChange).toHaveBeenCalledWith(
      JSON.stringify({ model: "{{event.chat.selected_model}}", prompt_template: "" }, null, 2),
    );
  });

  it("sets llm_task model from the model dropdown", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.RUN_LLM_TASK} paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getByRole("combobox"));
    const modelButtons = screen.getAllByRole("button", { name: /workflow-model/ });
    await user.click(modelButtons[modelButtons.length - 1]);

    expect(onChange).toHaveBeenCalledWith(JSON.stringify({ model: "workflow-model", prompt_template: "" }, null, 2));
  });

  it("preserves explicit llm_task fallback=continue", () => {
    render(
      <StepParamsEditor
        type={WORKFLOW_STEP_TYPE.RUN_LLM_TASK}
        paramsJson='{"fallback":"continue"}'
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByText("continue")).toBeInTheDocument();
  });
});
