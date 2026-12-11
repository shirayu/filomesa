import { describe, expect, it } from "vitest";
import { SYSTEM_ONE_QUESTION_TYPE } from "@/types/api/contracts.gen";
import type { DecisionInputPart } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import {
  convertDraftToRequest,
  createDraftLevel,
  createDraftOption,
  createDraftQuestion,
  createEmptyDraft,
  DECISION_STATE_FORMAT,
  type DecisionDraft,
  DRAFT_ISSUE,
  draftFromInputPart,
  draftHasInput,
} from "./decisionDraft";

const model = trustedWireModelId("llama/decider");

const draftWith = (overrides: Partial<DecisionDraft>): DecisionDraft => ({
  ...createEmptyDraft(model),
  stateText: "The package arrived damaged.",
  ...overrides,
});

describe("convertDraftToRequest", () => {
  it("converts each question type into the literal request shape with positional IDs", () => {
    const choice = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE, " What is wrong? "),
      options: [createDraftOption("damage", "Broken"), createDraftOption("delay")],
    };
    const score = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.SCORE, "How bad?"),
      levels: [createDraftLevel("mild"), createDraftLevel("severe")],
    };
    const noul = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL, "Refund?"),
      yesText: "Refund due",
      noText: "",
    };

    const result = convertDraftToRequest(draftWith({ questions: [choice, score, noul] }));

    expect(result).toEqual({
      ok: true,
      model,
      state: "The package arrived damaged.",
      questions: {
        q1: { type: "choice", instructions: "What is wrong?", criteria: { damage: "Broken", delay: "" } },
        q2: { type: "score", instructions: "How bad?", criteria: ["mild", "severe"] },
        q3: { type: "noul", instructions: "Refund?", criteria: { true: "Refund due", false: null } },
      },
      storedQuestions: {
        q1: {
          type: "choice",
          instructions: "What is wrong?",
          options: [
            { name: "damage", description: "Broken" },
            { name: "delay", description: "" },
          ],
        },
        q2: { type: "score", instructions: "How bad?", criteria: ["mild", "severe"] },
        q3: { type: "noul", instructions: "Refund?", criteria: { true: "Refund due", false: null } },
      },
    });
  });

  it("keeps the order the options were entered in, even for integer-like names", () => {
    const choice = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE, "Pick"),
      options: [createDraftOption("10"), createDraftOption("2")],
    };

    const result = convertDraftToRequest(draftWith({ questions: [choice] }));

    expect(result.ok && result.storedQuestions.q1).toMatchObject({
      options: [{ name: "10" }, { name: "2" }],
    });
  });

  it("omits noul criteria when both descriptions are empty", () => {
    const noul = createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL, "Refund?");

    const result = convertDraftToRequest(draftWith({ questions: [noul] }));

    expect(result).toMatchObject({ ok: true, questions: { q1: { type: "noul", instructions: "Refund?" } } });
    expect(result.ok && "criteria" in result.questions.q1).toBe(false);
  });

  it("parses JSON state and reports invalid JSON", () => {
    const question = createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.NOUL, "Is it?");

    expect(
      convertDraftToRequest(
        draftWith({ stateFormat: DECISION_STATE_FORMAT.JSON, stateText: '{"a": [1]}', questions: [question] }),
      ),
    ).toMatchObject({ ok: true, state: { a: [1] } });
    expect(
      convertDraftToRequest(
        draftWith({ stateFormat: DECISION_STATE_FORMAT.JSON, stateText: "{oops", questions: [question] }),
      ),
    ).toEqual({ ok: false, issues: [{ code: DRAFT_ISSUE.STATE_INVALID_JSON }] });
  });

  it("reports every blocking issue with the question it belongs to", () => {
    const choice = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE, ""),
      options: [createDraftOption("same"), createDraftOption("same")],
    };
    const score = {
      ...createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.SCORE, "Rate"),
      levels: [createDraftLevel("only")],
    };

    const result = convertDraftToRequest({ ...createEmptyDraft(null), questions: [choice, score] });

    expect(result).toEqual({
      ok: false,
      issues: [
        { code: DRAFT_ISSUE.MODEL_REQUIRED },
        { code: DRAFT_ISSUE.STATE_REQUIRED },
        { code: DRAFT_ISSUE.INSTRUCTIONS_REQUIRED, questionKey: choice.key },
        { code: DRAFT_ISSUE.OPTION_NAME_DUPLICATE, questionKey: choice.key },
        { code: DRAFT_ISSUE.LEVELS_OUT_OF_RANGE, questionKey: score.key },
      ],
    });
  });
});

describe("draftFromInputPart", () => {
  it("reopens a stored request so converting it again reproduces the stored questions", () => {
    const part: DecisionInputPart = {
      type: "decision_input",
      model,
      state: '{"ticket":7}',
      questions: {
        q1: {
          type: "choice",
          instructions: "Kind?",
          options: [
            { name: "zebra", description: "first" },
            { name: "ox", description: "" },
          ],
        },
        q2: { type: "score", instructions: "Rate", criteria: ["low", "high"] },
        q3: { type: "noul", instructions: "Ok?", criteria: { true: "yes", false: null } },
      },
    };

    const result = convertDraftToRequest(draftFromInputPart(part));

    expect(result).toMatchObject({ ok: true, model, state: '{"ticket":7}', storedQuestions: part.questions });
  });
});

describe("draftHasInput", () => {
  it("is false for a fresh draft and for whitespace-only fields", () => {
    expect(draftHasInput(createEmptyDraft(model))).toBe(false);
    expect(draftHasInput(draftWith({ stateText: "  ", questions: [createDraftQuestion("noul", " ")] }))).toBe(false);
  });

  it("is true once any state, instruction, option, level or yes/no text is typed", () => {
    const blank = createEmptyDraft(model);
    expect(draftHasInput({ ...blank, stateText: "x" })).toBe(true);
    expect(draftHasInput({ ...blank, questions: [createDraftQuestion("choice", "Pick")] })).toBe(true);
    const choice = createDraftQuestion("choice");
    if (choice.kind !== "choice") throw new Error("unreachable");
    expect(
      draftHasInput({ ...blank, questions: [{ ...choice, options: [createDraftOption("a"), createDraftOption()] }] }),
    ).toBe(true);
    const score = createDraftQuestion("score");
    if (score.kind !== "score") throw new Error("unreachable");
    expect(draftHasInput({ ...blank, questions: [{ ...score, levels: [createDraftLevel("low")] }] })).toBe(true);
    const noul = createDraftQuestion("noul");
    if (noul.kind !== "noul") throw new Error("unreachable");
    expect(draftHasInput({ ...blank, questions: [{ ...noul, noText: "never" }] })).toBe(true);
  });
});
