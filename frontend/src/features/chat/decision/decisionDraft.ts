import {
  SYSTEM_ONE_MAX_CHOICE_OPTIONS,
  SYSTEM_ONE_MAX_QUESTIONS,
  SYSTEM_ONE_MAX_SCORE_LEVELS,
  SYSTEM_ONE_MIN_SCORE_LEVELS,
  SYSTEM_ONE_QUESTION_TYPE,
  type SystemOneQuestionType,
} from "@/types/api/contracts.gen";
import type { DecisionInputPart, SystemOneRequest } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

type DecisionRequestQuestion = SystemOneRequest["questions"][string];
type DecisionState = SystemOneRequest["state"];

export const DECISION_STATE_FORMAT = { TEXT: "text", JSON: "json" } as const;
export type DecisionStateFormat = (typeof DECISION_STATE_FORMAT)[keyof typeof DECISION_STATE_FORMAT];

export interface DraftOption {
  key: string;
  name: string;
  description: string;
}

export interface DraftLevel {
  key: string;
  text: string;
}

export type DraftQuestion = { key: string; instructions: string } & (
  | { kind: typeof SYSTEM_ONE_QUESTION_TYPE.CHOICE; options: DraftOption[] }
  | { kind: typeof SYSTEM_ONE_QUESTION_TYPE.SCORE; levels: DraftLevel[] }
  | { kind: typeof SYSTEM_ONE_QUESTION_TYPE.NOUL; yesText: string; noText: string }
);

export interface DecisionDraft {
  modelId: WireModelId | null;
  stateFormat: DecisionStateFormat;
  stateText: string;
  questions: DraftQuestion[];
}

/** Closed set of reasons a draft cannot be sent; the panel maps each to a localized message. */
export const DRAFT_ISSUE = {
  MODEL_REQUIRED: "model-required",
  STATE_REQUIRED: "state-required",
  STATE_INVALID_JSON: "state-invalid-json",
  QUESTION_REQUIRED: "question-required",
  TOO_MANY_QUESTIONS: "too-many-questions",
  INSTRUCTIONS_REQUIRED: "instructions-required",
  OPTIONS_TOO_FEW: "options-too-few",
  OPTIONS_TOO_MANY: "options-too-many",
  OPTION_NAME_REQUIRED: "option-name-required",
  OPTION_NAME_DUPLICATE: "option-name-duplicate",
  LEVELS_OUT_OF_RANGE: "levels-out-of-range",
  LEVEL_TEXT_REQUIRED: "level-text-required",
} as const;
export type DraftIssueCode = (typeof DRAFT_ISSUE)[keyof typeof DRAFT_ISSUE];

export interface DraftIssue {
  code: DraftIssueCode;
  /** Draft question key the issue belongs to; absent for model/state issues. */
  questionKey?: string;
}

let draftKeyCounter = 0;
const nextKey = (prefix: string): string => {
  draftKeyCounter += 1;
  return `${prefix}-${draftKeyCounter}`;
};

export const createDraftOption = (name = "", description = ""): DraftOption => ({
  key: nextKey("option"),
  name,
  description,
});
export const createDraftLevel = (text = ""): DraftLevel => ({ key: nextKey("level"), text });

export const createDraftQuestion = (kind: SystemOneQuestionType, instructions = ""): DraftQuestion => {
  const base = { key: nextKey("question"), instructions };
  switch (kind) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return { ...base, kind, options: [createDraftOption(), createDraftOption()] };
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return { ...base, kind, levels: [createDraftLevel(), createDraftLevel(), createDraftLevel()] };
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return { ...base, kind, yesText: "", noText: "" };
  }
};

export const createEmptyDraft = (modelId: WireModelId | null = null): DecisionDraft => ({
  modelId,
  stateFormat: DECISION_STATE_FORMAT.TEXT,
  stateText: "",
  questions: [createDraftQuestion(SYSTEM_ONE_QUESTION_TYPE.CHOICE)],
});

const filled = (text: string): boolean => text.trim() !== "";

export const optionHasInput = (option: DraftOption): boolean => filled(option.name) || filled(option.description);

export const levelHasInput = (level: DraftLevel): boolean => filled(level.text);

export const questionHasInput = (question: DraftQuestion): boolean => {
  if (filled(question.instructions)) return true;
  switch (question.kind) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return question.options.some(optionHasInput);
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return question.levels.some(levelHasInput);
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return filled(question.yesText) || filled(question.noText);
  }
};

/** True when the draft holds text the user typed; a draft of only blank fields loses nothing when cleared. */
export const draftHasInput = (draft: DecisionDraft): boolean =>
  filled(draft.stateText) || draft.questions.some(questionHasInput);

const questionToDraft = (question: DecisionInputPart["questions"][string]): DraftQuestion => {
  const base = { key: nextKey("question"), instructions: question.instructions };
  switch (question.type) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return {
        ...base,
        kind: question.type,
        options: question.options.map((option) => createDraftOption(option.name, option.description ?? "")),
      };
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return { ...base, kind: question.type, levels: question.criteria.map((text) => createDraftLevel(text)) };
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return {
        ...base,
        kind: question.type,
        yesText: question.criteria?.true ?? "",
        noText: question.criteria?.false ?? "",
      };
  }
};

/** Reopens a stored request for editing; a reuse starts from the captured input and never mutates it. */
export const draftFromInputPart = (part: DecisionInputPart): DecisionDraft => ({
  modelId: part.model,
  stateFormat: DECISION_STATE_FORMAT.TEXT,
  stateText: part.state,
  questions: Object.values(part.questions).map(questionToDraft),
});

const trimmedOrNull = (text: string): string | null => (text.trim() === "" ? null : text.trim());

const optionIssues = (question: DraftQuestion & { kind: "choice" }): DraftIssue[] => {
  const issues: DraftIssue[] = [];
  const questionKey = question.key;
  if (question.options.length < 2) issues.push({ code: DRAFT_ISSUE.OPTIONS_TOO_FEW, questionKey });
  if (question.options.length > SYSTEM_ONE_MAX_CHOICE_OPTIONS) {
    issues.push({ code: DRAFT_ISSUE.OPTIONS_TOO_MANY, questionKey });
  }
  const names = question.options.map((option) => option.name.trim());
  if (names.some((name) => name === "")) issues.push({ code: DRAFT_ISSUE.OPTION_NAME_REQUIRED, questionKey });
  if (new Set(names.filter((name) => name !== "")).size !== names.filter((name) => name !== "").length) {
    issues.push({ code: DRAFT_ISSUE.OPTION_NAME_DUPLICATE, questionKey });
  }
  return issues;
};

const levelIssues = (question: DraftQuestion & { kind: "score" }): DraftIssue[] => {
  const issues: DraftIssue[] = [];
  const questionKey = question.key;
  if (question.levels.length < SYSTEM_ONE_MIN_SCORE_LEVELS || question.levels.length > SYSTEM_ONE_MAX_SCORE_LEVELS) {
    issues.push({ code: DRAFT_ISSUE.LEVELS_OUT_OF_RANGE, questionKey });
  }
  if (question.levels.some((level) => level.text.trim() === "")) {
    issues.push({ code: DRAFT_ISSUE.LEVEL_TEXT_REQUIRED, questionKey });
  }
  return issues;
};

const questionIssues = (question: DraftQuestion): DraftIssue[] => {
  const issues: DraftIssue[] =
    question.instructions.trim() === "" ? [{ code: DRAFT_ISSUE.INSTRUCTIONS_REQUIRED, questionKey: question.key }] : [];
  if (question.kind === SYSTEM_ONE_QUESTION_TYPE.CHOICE) issues.push(...optionIssues(question));
  if (question.kind === SYSTEM_ONE_QUESTION_TYPE.SCORE) issues.push(...levelIssues(question));
  return issues;
};

const parseState = (draft: DecisionDraft): { state: DecisionState } | { issue: DraftIssue } => {
  if (draft.stateText.trim() === "") return { issue: { code: DRAFT_ISSUE.STATE_REQUIRED } };
  if (draft.stateFormat === DECISION_STATE_FORMAT.TEXT) return { state: draft.stateText };
  try {
    const parsed: DecisionState = JSON.parse(draft.stateText);
    return { state: parsed };
  } catch {
    return { issue: { code: DRAFT_ISSUE.STATE_INVALID_JSON } };
  }
};

const draftQuestionToRequest = (question: DraftQuestion): DecisionRequestQuestion => {
  const instructions = question.instructions.trim();
  switch (question.kind) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return {
        type: question.kind,
        instructions,
        criteria: Object.fromEntries(question.options.map((option) => [option.name.trim(), option.description.trim()])),
      };
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return { type: question.kind, instructions, criteria: question.levels.map((level) => level.text.trim()) };
    case SYSTEM_ONE_QUESTION_TYPE.NOUL: {
      const yes = trimmedOrNull(question.yesText);
      const no = trimmedOrNull(question.noText);
      return {
        type: question.kind,
        instructions,
        ...(yes === null && no === null ? {} : { criteria: { true: yes, false: no } }),
      };
    }
  }
};

type StoredDecisionQuestion = DecisionInputPart["questions"][string];

/** Stored form of a draft question: choice options stay an ordered list because stored object keys have no order. */
const draftQuestionToStored = (question: DraftQuestion): StoredDecisionQuestion => {
  const instructions = question.instructions.trim();
  switch (question.kind) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return {
        type: question.kind,
        instructions,
        options: question.options.map((option) => ({
          name: option.name.trim(),
          description: option.description.trim(),
        })),
      };
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return { type: question.kind, instructions, criteria: question.levels.map((level) => level.text.trim()) };
    case SYSTEM_ONE_QUESTION_TYPE.NOUL: {
      const yes = trimmedOrNull(question.yesText);
      const no = trimmedOrNull(question.noText);
      return {
        type: question.kind,
        instructions,
        ...(yes === null && no === null ? {} : { criteria: { true: yes, false: no } }),
      };
    }
  }
};

/** Question IDs are positional (`q1`, `q2`, ...) so answers stay correlated without a user-managed key. */
const decisionQuestionId = (index: number): string => `q${index + 1}`;

export type DraftConversion =
  | {
      ok: true;
      model: WireModelId;
      state: DecisionState;
      questions: SystemOneRequest["questions"];
      /** The same questions in the order entered, in the form saved on the chat message. */
      storedQuestions: DecisionInputPart["questions"];
    }
  | { ok: false; issues: DraftIssue[] };

export const convertDraftToRequest = (draft: DecisionDraft): DraftConversion => {
  const issues: DraftIssue[] = [];
  if (draft.modelId === null) issues.push({ code: DRAFT_ISSUE.MODEL_REQUIRED });
  const parsedState = parseState(draft);
  if ("issue" in parsedState) issues.push(parsedState.issue);
  if (draft.questions.length === 0) issues.push({ code: DRAFT_ISSUE.QUESTION_REQUIRED });
  if (draft.questions.length > SYSTEM_ONE_MAX_QUESTIONS) issues.push({ code: DRAFT_ISSUE.TOO_MANY_QUESTIONS });
  issues.push(...draft.questions.flatMap(questionIssues));
  if (issues.length > 0 || draft.modelId === null || "issue" in parsedState) return { ok: false, issues };
  return {
    ok: true,
    model: draft.modelId,
    state: parsedState.state,
    questions: Object.fromEntries(
      draft.questions.map((question, index) => [decisionQuestionId(index), draftQuestionToRequest(question)]),
    ),
    storedQuestions: Object.fromEntries(
      draft.questions.map((question, index) => [decisionQuestionId(index), draftQuestionToStored(question)]),
    ),
  };
};
