import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SYSTEM_ONE_MAX_QUESTIONS, SYSTEM_ONE_QUESTION_TYPE } from "@/types/api/contracts.gen";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { DecisionPanel } from "./DecisionPanel";
import { createDraftQuestion, createEmptyDraft, DRAFT_ISSUE } from "./decisionDraft";
import { DECISION_PHASE, type DecisionAction } from "./useDecisionAction";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, values?: Record<string, unknown>) => (values ? `${key}:${JSON.stringify(values)}` : key),
  }),
}));

const model = trustedWireModelId("llama/decider");
const decisionModel: ModelResponse = {
  id: model,
  name: "Decider",
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey("mk1:decider:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:decider"),
  capabilities: { decision_output: "supported", image_input: "unsupported" },
};

const action = (overrides: Partial<DecisionAction> = {}): DecisionAction => ({
  isTempMode: false,
  openReuse: vi.fn(),
  clearInputs: vi.fn(),
  reuseImageCount: 0,
  draft: { ...createEmptyDraft(model), stateText: "state", questions: [createDraftQuestion("noul", "Is it?")] },
  setDraft: vi.fn(),
  decisionModels: [decisionModel],
  modelCatalogStatus: "ready",
  phase: DECISION_PHASE.IDLE,
  issues: [],
  isBusy: false,
  unavailableReason: undefined,
  isModelUnavailable: false,
  isContentLoading: false,
  hasUnsavedResult: false,
  run: vi.fn(),
  retrySave: vi.fn(),
  discardResult: vi.fn(),
  ...overrides,
});

const noAttachments = { imageCount: 0, totalCount: 0, hasUnsupportedAttachment: false };

describe("DecisionPanel", () => {
  it("keeps attachment, question, clear, and run actions in one accessible action row", () => {
    render(
      <DecisionPanel
        action={action()}
        attachments={noAttachments}
        attachMenu={
          <button type="button" aria-label="Attach image">
            Attach
          </button>
        }
        onRun={vi.fn()}
      />,
    );

    const panel = screen.getByRole("region", { name: "chat.decision.title" });
    const row = screen.getByTestId("decision-panel-actions");
    expect(panel).toBeInTheDocument();
    expect(panel).not.toContainElement(screen.queryByRole("heading", { name: "chat.decision.title" }));
    for (const name of [
      "Attach image",
      "chat.decision.addQuestionMenu",
      "chat.decision.clearInputs",
      "chat.decision.run",
    ]) {
      expect(row).toContainElement(screen.getByRole("button", { name }));
    }
    for (const name of ["chat.decision.addQuestionMenu", "chat.decision.clearInputs", "chat.decision.run"]) {
      const button = screen.getByRole("button", { name });
      expect(button).toHaveAttribute("title", name);
      expect(button).toHaveAttribute("aria-label", name);
    }
  });

  it("places Clear directly before Run, apart from the input-adding actions", () => {
    render(<DecisionPanel action={action()} attachments={noAttachments} onRun={vi.fn()} />);

    const clear = screen.getByRole("button", { name: "chat.decision.clearInputs" });
    const run = screen.getByRole("button", { name: "chat.decision.run" });
    const addQuestion = screen.getByRole("button", { name: "chat.decision.addQuestionMenu" });
    expect(clear.nextElementSibling).toBe(run);
    expect(clear.parentElement).not.toContainElement(addQuestion);
  });

  it.each([
    ["choice", SYSTEM_ONE_QUESTION_TYPE.CHOICE],
    ["score", SYSTEM_ONE_QUESTION_TYPE.SCORE],
    ["noul", SYSTEM_ONE_QUESTION_TYPE.NOUL],
  ] as const)("adds a %s question from the action-row menu", async (kindName, kind) => {
    const setDraft = vi.fn();
    render(<DecisionPanel action={action({ setDraft })} attachments={noAttachments} onRun={vi.fn()} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "chat.decision.addQuestionMenu" }));
    const menuItem = screen.getByRole("menuitem", { name: `chat.decision.addQuestion.${kindName}` });
    expect(menuItem).toBeInTheDocument();
    await user.click(menuItem);

    expect(setDraft).toHaveBeenCalledOnce();
    const nextDraft = setDraft.mock.calls[0][0];
    expect(nextDraft.questions).toHaveLength(2);
    expect(nextDraft.questions[1].kind).toBe(kind);
  });

  it("disables the question menu at the maximum question count", () => {
    const questions = Array.from({ length: SYSTEM_ONE_MAX_QUESTIONS }, () =>
      createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL),
    );
    render(
      <DecisionPanel
        action={action({ draft: { ...createEmptyDraft(model), questions } })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "chat.decision.addQuestionMenu" })).toBeDisabled();
  });

  it("runs from the panel without any retention note", async () => {
    const onRun = vi.fn();
    render(<DecisionPanel action={action()} attachments={noAttachments} onRun={onRun} />);

    expect(screen.getByTestId("decision-panel")).toBeInTheDocument();
    expect(screen.queryByText("chat.decision.description")).not.toBeInTheDocument();
    expect(screen.queryByText("chat.decision.disclaimer")).not.toBeInTheDocument();
    expect(screen.queryByText(/chat\.decision\.retention/)).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "chat.decision.run" }));

    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it("asks for confirmation before clearing entered inputs and clears only after it", async () => {
    const onClear = vi.fn();
    render(<DecisionPanel action={action()} attachments={noAttachments} onRun={vi.fn()} onClear={onClear} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "chat.decision.clearInputs" }));
    expect(onClear).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "chat.decision.clearConfirm.cancel" }));
    expect(onClear).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "chat.decision.clearInputs" }));
    await user.click(screen.getByRole("button", { name: "chat.decision.clearConfirm.confirm" }));
    expect(onClear).toHaveBeenCalledOnce();
  });

  it("asks for confirmation when only a non-image attachment would be discarded", async () => {
    const onClear = vi.fn();
    render(
      <DecisionPanel
        action={action({ draft: createEmptyDraft(model) })}
        attachments={{ imageCount: 0, totalCount: 1, hasUnsupportedAttachment: true }}
        onRun={vi.fn()}
        onClear={onClear}
      />,
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "chat.decision.clearInputs" }));

    expect(onClear).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "chat.decision.clearConfirm.confirm" })).toBeInTheDocument();
  });

  it("clears at once when there is nothing entered to lose", async () => {
    const onClear = vi.fn();
    render(
      <DecisionPanel
        action={action({ draft: createEmptyDraft(model) })}
        attachments={noAttachments}
        onRun={vi.fn()}
        onClear={onClear}
      />,
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "chat.decision.clearInputs" }));

    expect(onClear).toHaveBeenCalledOnce();
  });

  it("confirms clearing when only images are attached", async () => {
    const onClear = vi.fn();
    render(
      <DecisionPanel
        action={action({ draft: createEmptyDraft(model) })}
        attachments={{ imageCount: 1, totalCount: 1, hasUnsupportedAttachment: false }}
        onRun={vi.fn()}
        onClear={onClear}
      />,
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "chat.decision.clearInputs" }));

    expect(onClear).not.toHaveBeenCalled();
    expect(screen.getByText("chat.decision.clearConfirm.title")).toBeInTheDocument();
  });

  it("bounds its own height and scrolls only the form so Run and Clear stay reachable", () => {
    render(<DecisionPanel action={action()} attachments={noAttachments} onRun={vi.fn()} />);

    const panel = screen.getByTestId("decision-panel");
    expect(panel.className).toMatch(/max-h-\[\d+vh\]/);
    expect(panel).not.toHaveClass("overflow-y-auto");
    const scroller = screen.getByTestId("decision-panel-scroll");
    expect(scroller).toHaveClass("overflow-y-auto");
    expect(panel).toContainElement(scroller);
    expect(scroller).not.toContainElement(screen.getByRole("button", { name: "chat.decision.run" }));
    expect(scroller).not.toContainElement(screen.getByRole("button", { name: "chat.decision.clearInputs" }));
  });

  it("offers retry and discard instead of Run while a result waits for its save", async () => {
    const retrySave = vi.fn();
    const discardResult = vi.fn();
    render(
      <DecisionPanel
        action={action({ hasUnsavedResult: true, phase: DECISION_PHASE.SAVE_FAILED, retrySave, discardResult })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "chat.decision.run" })).not.toBeInTheDocument();
    expect(screen.getByText("chat.decision.status.saveFailed")).toBeInTheDocument();
    const user = userEvent.setup();
    const retryButton = screen.getByRole("button", { name: "chat.decision.retrySave" });
    const discardButton = screen.getByRole("button", { name: "chat.decision.discardResult" });
    expect(retryButton).toHaveAttribute("title", "chat.decision.retrySave");
    expect(retryButton).toHaveAttribute("aria-label", "chat.decision.retrySave");
    expect(discardButton).toHaveAttribute("title", "chat.decision.discardResult");
    expect(discardButton).toHaveAttribute("aria-label", "chat.decision.discardResult");
    await user.click(retryButton);
    await user.click(discardButton);

    expect(retrySave).toHaveBeenCalledTimes(1);
    expect(discardResult).toHaveBeenCalledTimes(1);
  });

  it("blocks Run for attachments a decision model cannot take and for models without image input", () => {
    const { rerender } = render(
      <DecisionPanel
        action={action()}
        attachments={{ imageCount: 0, totalCount: 1, hasUnsupportedAttachment: true }}
        onRun={vi.fn()}
      />,
    );
    expect(screen.getByText("chat.decision.attachments.unsupported")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.decision.run" })).toBeDisabled();

    rerender(
      <DecisionPanel
        action={action()}
        attachments={{ imageCount: 1, totalCount: 1, hasUnsupportedAttachment: false }}
        onRun={vi.fn()}
      />,
    );
    expect(screen.getByText("chat.decision.attachments.modelWithoutImages")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.decision.run" })).toBeDisabled();
  });

  it("explains when no decision model exists", () => {
    render(
      <DecisionPanel
        action={action({ decisionModels: [], modelCatalogStatus: "empty" })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByText("chat.decision.model.empty")).toBeInTheDocument();
  });

  it("names a selected model that disappeared from an otherwise loaded empty catalog", () => {
    render(
      <DecisionPanel
        action={action({ decisionModels: [], modelCatalogStatus: "empty", isModelUnavailable: true })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByText('chat.decision.model.unavailableNamed:{"model":"llama/decider"}')).toBeInTheDocument();
    expect(screen.getByText("chat.decision.model.requirement")).toBeInTheDocument();
  });

  it.each([
    ["loading", "chat.decision.model.loading"],
    ["error", "chat.decision.model.loadError"],
  ] as const)("distinguishes a %s catalog from an empty catalog", (modelCatalogStatus, message) => {
    render(
      <DecisionPanel
        action={action({ decisionModels: [], modelCatalogStatus })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByText(message)).toBeInTheDocument();
    expect(screen.queryByText("chat.decision.model.empty")).not.toBeInTheDocument();
  });

  it("offers no chat-only controls and leaves the ready model to the header selector", () => {
    render(<DecisionPanel action={action()} attachments={noAttachments} onRun={vi.fn()} />);

    expect(screen.queryByTestId("decision-model-status")).not.toBeInTheDocument();
    expect(screen.queryByTestId("chat-send-button")).not.toBeInTheDocument();
    expect(screen.queryByTestId("decision-model-select")).not.toBeInTheDocument();
  });

  it("blocks Run and names the missing model when the selected model is unavailable", () => {
    render(
      <DecisionPanel
        action={action({ isModelUnavailable: true, decisionModels: [decisionModel] })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByText("chat.decision.model.unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.decision.run" })).toBeDisabled();
  });

  it("blocks Run while the session content is loading", () => {
    render(<DecisionPanel action={action({ isContentLoading: true })} attachments={noAttachments} onRun={vi.fn()} />);

    expect(screen.getByText("chat.decision.loading")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.decision.run" })).toBeDisabled();
  });

  it("keeps the footer notes to the blocking reason", () => {
    render(
      <DecisionPanel
        action={action()}
        attachments={{ imageCount: 2, totalCount: 2, hasUnsupportedAttachment: true }}
        onRun={vi.fn()}
      />,
    );

    const notes = screen.getByTestId("decision-panel").querySelectorAll("p.text-xs");
    expect(Array.from(notes).map((note) => note.textContent)).toEqual(["chat.decision.attachments.unsupported"]);
    expect(screen.queryByText(/chat\.decision\.attachments\.images/)).not.toBeInTheDocument();
  });

  it("reports the saved images a reuse reuses because the message box does not preview them", () => {
    render(<DecisionPanel action={action({ reuseImageCount: 2 })} attachments={noAttachments} onRun={vi.fn()} />);

    expect(screen.getByText('chat.decision.attachments.reused:{"count":2}')).toBeInTheDocument();
  });

  it("reports a missing model selection", () => {
    render(
      <DecisionPanel
        action={action({ issues: [{ code: DRAFT_ISSUE.MODEL_REQUIRED }] })}
        attachments={noAttachments}
        onRun={vi.fn()}
      />,
    );

    expect(screen.getByTestId("decision-model-status")).toBeInTheDocument();
    expect(screen.getByText("chat.decision.issues.modelRequired")).toBeInTheDocument();
  });
  describe("collapse", () => {
    const collapse = (user: ReturnType<typeof userEvent.setup>) =>
      user.click(screen.getByRole("button", { name: "chat.decision.collapse" }));

    it("hides the form but keeps the draft and the Run button", async () => {
      const onRun = vi.fn();
      const props = { attachments: noAttachments, onRun };
      const current = action();
      render(<DecisionPanel action={current} {...props} />);
      const user = userEvent.setup();

      await collapse(user);

      expect(screen.getByTestId("decision-panel-scroll")).not.toBeVisible();
      expect(screen.getByRole("button", { name: "chat.decision.expand" })).toHaveAttribute("aria-expanded", "false");
      expect(screen.queryByRole("button", { name: "chat.decision.clearInputs" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "chat.decision.addQuestionMenu" })).not.toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "chat.decision.run" }));
      expect(onRun).toHaveBeenCalledTimes(1);

      await user.click(screen.getByRole("button", { name: "chat.decision.expand" }));
      expect(screen.getByTestId("decision-panel-scroll")).toBeVisible();
    });

    it("expands again when validation issues or an unsaved result need attention", async () => {
      const current = action();
      const { rerender } = render(<DecisionPanel action={current} attachments={noAttachments} onRun={vi.fn()} />);
      await collapse(userEvent.setup());

      rerender(
        <DecisionPanel
          action={{ ...current, issues: [{ code: DRAFT_ISSUE.MODEL_REQUIRED }] }}
          attachments={noAttachments}
          onRun={vi.fn()}
        />,
      );
      expect(screen.getByTestId("decision-panel-scroll")).toBeVisible();

      rerender(
        <DecisionPanel
          action={{ ...current, hasUnsavedResult: true, phase: DECISION_PHASE.SAVE_FAILED }}
          attachments={noAttachments}
          onRun={vi.fn()}
        />,
      );
      expect(screen.getByRole("button", { name: "chat.decision.retrySave" })).toBeInTheDocument();
    });

    it("expands when the draft is replaced from outside, as a reuse does", async () => {
      const current = action();
      const { rerender } = render(<DecisionPanel action={current} attachments={noAttachments} onRun={vi.fn()} />);
      await collapse(userEvent.setup());

      rerender(
        <DecisionPanel
          action={{ ...current, draft: { ...current.draft, stateText: "reuse" } }}
          attachments={noAttachments}
          onRun={vi.fn()}
        />,
      );
      expect(screen.getByTestId("decision-panel-scroll")).toBeVisible();
    });

    it("collapses after a run is saved", () => {
      const current = action({ phase: DECISION_PHASE.SAVING });
      const { rerender } = render(<DecisionPanel action={current} attachments={noAttachments} onRun={vi.fn()} />);

      rerender(
        <DecisionPanel
          action={{ ...current, phase: DECISION_PHASE.IDLE }}
          attachments={noAttachments}
          onRun={vi.fn()}
        />,
      );

      expect(screen.getByTestId("decision-panel-scroll")).not.toBeVisible();
    });
  });
});
