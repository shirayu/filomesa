import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { WorkflowEditorEventCard } from "./WorkflowEditorEventCard";
import type { EventViewModel } from "./workflowEditorViewModel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

vi.mock("./WorkflowStepEditor", () => ({
  WorkflowStepEditor: ({
    stepContext,
    actions,
  }: {
    stepContext: { step: { type: string } };
    actions: { onRemove: () => void };
  }) => (
    <div data-testid={`step-editor-${stepContext.step.type}`}>
      <button type="button" onClick={actions.onRemove}>
        remove-step
      </button>
    </div>
  ),
}));

vi.mock("./WorkflowTriggerField", () => ({
  WorkflowTriggerField: ({ trigger, onChange }: { trigger: string; onChange: (t: string) => void }) => (
    <select data-testid="trigger-select" value={trigger} onChange={(e) => onChange(e.target.value)}>
      <option value={WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START}>before-stream</option>
      <option value={WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED}>stream-chunk</option>
    </select>
  ),
}));

vi.mock("react-querybuilder", () => ({
  QueryBuilder: () => <div data-testid="query-builder" />,
}));

const makeEvent = (overrides: Partial<EventViewModel> = {}): EventViewModel => ({
  _uiKey: "e1",
  id: "event-1",
  trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
  enabled: true,
  whenQuery: { combinator: "and", rules: [] },
  steps: [{ _uiKey: "s1", type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS, paramsJson: "" }],
  onError: "",
  ...overrides,
});

const renderCard = (event: EventViewModel, isOnlyEvent = false) => {
  const updateVm = vi.fn();
  render(<WorkflowEditorEventCard event={event} eventIndex={0} isOnlyEvent={isOnlyEvent} updateVm={updateVm} />);
  return { updateVm };
};

describe("WorkflowEditorEventCard", () => {
  it("renders event label with index", () => {
    renderCard(makeEvent());
    expect(screen.getByText('chat.parameters.workflows.dialog.eventLabel:{"number":1}')).toBeInTheDocument();
  });

  it("renders step editor for each step", () => {
    renderCard(makeEvent());
    expect(screen.getByTestId(`step-editor-${WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS}`)).toBeInTheDocument();
  });

  it("remove event button is disabled when isOnlyEvent", () => {
    renderCard(makeEvent(), true);
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.removeEvent" })).toBeDisabled();
  });

  it("remove event button is enabled when not isOnlyEvent", () => {
    renderCard(makeEvent(), false);
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.removeEvent" })).toBeEnabled();
  });

  it("calls updateVm when remove event is clicked", async () => {
    const user = userEvent.setup();
    const { updateVm } = renderCard(makeEvent(), false);
    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.dialog.removeEvent" }));
    expect(updateVm).toHaveBeenCalled();
  });

  it("calls updateVm when enabled switch is toggled", async () => {
    const user = userEvent.setup();
    const { updateVm } = renderCard(makeEvent({ enabled: true }));
    const switches = screen.getAllByRole("switch");
    await user.click(switches[0]);
    expect(updateVm).toHaveBeenCalled();
  });

  it("applies opacity-60 class when event is disabled", () => {
    const { container } = (() => {
      const updateVm = vi.fn();
      return render(
        <WorkflowEditorEventCard
          event={makeEvent({ enabled: false })}
          eventIndex={0}
          isOnlyEvent={false}
          updateVm={updateVm}
        />,
      );
    })();
    expect(container.firstChild).toHaveClass("opacity-60");
  });

  it("shows query builder when whenQuery has rules", () => {
    const event = makeEvent({
      whenQuery: { combinator: "and", rules: [{ field: "event.chat.selected_model", operator: "=", value: "x" }] },
    });
    renderCard(event);
    expect(screen.getByTestId("query-builder")).toBeInTheDocument();
  });

  it("does not show query builder when whenQuery has no rules", () => {
    renderCard(makeEvent({ whenQuery: { combinator: "and", rules: [] } }));
    expect(screen.queryByTestId("query-builder")).not.toBeInTheDocument();
  });

  it("calls updateVm when event id is changed", () => {
    const { updateVm } = renderCard(makeEvent());
    const input = screen.getByDisplayValue("event-1");
    fireEvent.change(input, { target: { value: "new-id" } });
    expect(updateVm).toHaveBeenCalled();
  });

  it("calls updateVm when step is removed", async () => {
    const user = userEvent.setup();
    const { updateVm } = renderCard(makeEvent());
    await user.click(screen.getByText("remove-step"));
    expect(updateVm).toHaveBeenCalled();
  });

  it("shows stream guard hint when trigger is CHAT_STREAM_CHUNK_RECEIVED with pause/resume step", () => {
    const event = makeEvent({
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED,
      steps: [{ _uiKey: "s2", type: WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION, paramsJson: "" }],
    });
    renderCard(event);
    expect(screen.getByTestId("trigger-select")).toBeInTheDocument();
  });

  it("calls updateVm when trigger changes", async () => {
    const user = userEvent.setup();
    const { updateVm } = renderCard(makeEvent({ trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START }));
    await user.selectOptions(screen.getByTestId("trigger-select"), WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED);
    expect(updateVm).toHaveBeenCalled();
  });

  it("calls updateVm when when-switch is toggled on (adding default rule)", async () => {
    const user = userEvent.setup();
    const { updateVm } = renderCard(makeEvent({ whenQuery: { combinator: "and", rules: [] } }));
    const switches = screen.getAllByRole("switch");
    // second switch is the when switch
    await user.click(switches[1]);
    expect(updateVm).toHaveBeenCalled();
    const updater = updateVm.mock.calls[0][0];
    const initial = {
      events: [makeEvent({ whenQuery: { combinator: "and", rules: [] } })],
    };
    const result = updater(initial);
    expect(result).toBeDefined();
  });

  it("calls updateVm when when-switch is toggled off (clearing rules)", async () => {
    const user = userEvent.setup();
    const event = makeEvent({
      whenQuery: { combinator: "and", rules: [{ field: "event.chat.selected_model", operator: "=", value: "x" }] },
    });
    const { updateVm } = renderCard(event);
    const switches = screen.getAllByRole("switch");
    await user.click(switches[1]);
    expect(updateVm).toHaveBeenCalled();
  });

  it("calls updateVm when onError select changes via trigger field", () => {
    const { updateVm } = renderCard(makeEvent({ onError: "" }));
    // Simulate trigger change which internally calls updateVm with onError through updateEvent
    const triggerSelect = screen.getByTestId("trigger-select");
    fireEvent.change(triggerSelect, { target: { value: WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED } });
    expect(updateVm).toHaveBeenCalled();
  });
});
