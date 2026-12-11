import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SYSTEM_ONE_QUESTION_TYPE } from "@/types/api/contracts.gen";
import { DecisionForm } from "./DecisionForm";
import {
  createDraftLevel,
  createDraftOption,
  createDraftQuestion,
  createEmptyDraft,
  type DecisionDraft,
} from "./decisionDraft";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, values?: Record<string, unknown>) => (values ? `${key}:${JSON.stringify(values)}` : key),
  }),
}));

const renderForm = (draft: DecisionDraft, onDraftChange = vi.fn()) => {
  render(
    <DecisionForm
      draft={draft}
      onDraftChange={onDraftChange}
      decisionModels={[]}
      modelCatalogStatus="ready"
      issues={[]}
      disabled={false}
    />,
  );
  return onDraftChange;
};

describe("DecisionForm", () => {
  it("shows no always-on help text and names each question input by its number", () => {
    renderForm({
      ...createEmptyDraft(),
      questions: [
        createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE),
        createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.SCORE),
        createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL),
      ],
    });

    expect(screen.queryByText(/chat\.decision\.(choice|score|noul)\.help/)).not.toBeInTheDocument();
    expect(screen.getByLabelText('chat.decision.question.instructions:{"number":1}')).toBeInTheDocument();
    expect(screen.getByLabelText('chat.decision.question.instructions:{"number":3}')).toBeInTheDocument();
  });

  it("keeps the score level range in the level placeholder instead of a help line", () => {
    renderForm({ ...createEmptyDraft(), questions: [createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.SCORE)] });

    const input = screen.getByLabelText('chat.decision.score.levelText:{"level":0}');
    expect(input.getAttribute("placeholder")).toContain("chat.decision.score.levelPlaceholder");
    expect(input.getAttribute("placeholder")).toContain('"max"');
  });

  it("confirms before removing a question, option or level that holds text, and only then removes it", async () => {
    const user = userEvent.setup();
    const typed = createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE, "Pick one");
    const onDraftChange = renderForm({
      ...createEmptyDraft(),
      questions: [typed, createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL)],
    });

    await user.click(screen.getByRole("button", { name: 'chat.decision.question.remove:{"number":1}' }));
    expect(onDraftChange).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "chat.decision.removeConfirm.cancel" }));
    expect(onDraftChange).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: 'chat.decision.question.remove:{"number":1}' }));
    await user.click(screen.getByRole("button", { name: "chat.decision.removeConfirm.confirm" }));
    expect(onDraftChange).toHaveBeenCalledOnce();
  });

  it("removes an empty question at once", async () => {
    const onDraftChange = renderForm({
      ...createEmptyDraft(),
      questions: [
        createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE),
        createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL),
      ],
    });

    await userEvent.setup().click(screen.getByRole("button", { name: 'chat.decision.question.remove:{"number":2}' }));

    expect(onDraftChange).toHaveBeenCalledOnce();
  });

  it("confirms before removing a filled option and a filled score level", async () => {
    const user = userEvent.setup();
    const choice = createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE);
    const score = createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.SCORE);
    if (choice.kind !== "choice" || score.kind !== "score") throw new Error("unexpected question kind");
    choice.options = [createDraftOption("yes"), createDraftOption(), createDraftOption()];
    score.levels = [createDraftLevel("low"), createDraftLevel(), createDraftLevel()];
    const onDraftChange = renderForm({ ...createEmptyDraft(), questions: [choice, score] });

    await user.click(screen.getByRole("button", { name: 'chat.decision.choice.removeOption:{"number":1}' }));
    await user.click(screen.getByRole("button", { name: "chat.decision.removeConfirm.cancel" }));
    await user.click(screen.getByRole("button", { name: 'chat.decision.score.removeLevel:{"level":0}' }));
    await user.click(screen.getByRole("button", { name: "chat.decision.removeConfirm.cancel" }));
    expect(onDraftChange).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: 'chat.decision.choice.removeOption:{"number":2}' }));
    expect(onDraftChange).toHaveBeenCalledOnce();
  });
});
