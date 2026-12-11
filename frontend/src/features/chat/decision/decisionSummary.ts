import { SYSTEM_ONE_QUESTION_TYPE } from "@/types/api/contracts.gen";
import type {
  DecisionChoiceQuestion,
  DecisionInputPart,
  DecisionOutputPart,
  SystemOneNoulQuestion,
  SystemOneRequest,
  SystemOneScoreQuestion,
} from "@/types/api/types.gen";

type DecisionQuestion = DecisionInputPart["questions"][string];
type DecisionAnswer = DecisionOutputPart["answers"][string];

const stableJson = (value: unknown): string => {
  if (Array.isArray(value)) return `[${value.map(stableJson).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return `{${entries.map(([key, entry]) => `${JSON.stringify(key)}:${stableJson(entry)}`).join(",")}}`;
  }
  return JSON.stringify(value);
};

/** State text as the model evaluates it: strings pass through, other JSON becomes deterministic JSON text. */
export const serializeDecisionState = (state: SystemOneRequest["state"]): string =>
  typeof state === "string" ? state : stableJson(state);

const described = (name: string, description: string): string => (description ? `${name} (${description})` : name);

const choiceLines = (id: string, question: DecisionChoiceQuestion): string[] => [
  `- ${id} [choose one option]: ${question.instructions}`,
  `  Options: ${question.options.map((option) => described(option.name, option.description ?? "")).join("; ")}`,
];

const scoreLines = (id: string, question: SystemOneScoreQuestion): string[] => [
  `- ${id} [rate on an ordered scale, lowest level first]: ${question.instructions}`,
  `  Levels: ${question.criteria.map((text, index) => `${index} = ${text}`).join("; ")}`,
];

const noulLines = (id: string, question: SystemOneNoulQuestion): string[] => {
  const lines = [`- ${id} [yes/no judgement]: ${question.instructions}`];
  const criteria = question.criteria;
  if (criteria && (criteria.true || criteria.false)) {
    lines.push(`  Yes means: ${criteria.true || "-"}; No means: ${criteria.false || "-"}`);
  }
  return lines;
};

const questionLines = (id: string, question: DecisionQuestion): string[] => {
  switch (question.type) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE:
      return choiceLines(id, question);
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return scoreLines(id, question);
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return noulLines(id, question);
  }
};

const answerLine = (id: string, answer: DecisionAnswer): string => {
  switch (answer.type) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE: {
      // Stored object key order is not meaningful, so the distribution is ordered by the values themselves.
      const distribution = Object.entries(answer.probabilities)
        .sort(([nameA, a], [nameB, b]) => b - a || (nameA < nameB ? -1 : nameA > nameB ? 1 : 0))
        .map(([option, probability]) => `${option} ${probability.toFixed(3)}`)
        .join(", ");
      return `- ${id}: chose ${answer.choice} (${distribution})`;
    }
    case SYSTEM_ONE_QUESTION_TYPE.SCORE: {
      const distribution = answer.probabilities
        .map((probability, index) => `${index} ${probability.toFixed(3)}`)
        .join(", ");
      return `- ${id}: expected level ${answer.score.toFixed(2)} (${distribution})`;
    }
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return `- ${id}: probability of yes ${answer.noul.toFixed(3)}`;
  }
};

/** Deterministic display text for a Decision request, used by copy. It is never sent to a provider. */
export const summarizeDecisionInput = (part: DecisionInputPart): string =>
  [
    `Decision request to model ${part.model}.`,
    `State: ${part.state}`,
    "Questions:",
    ...Object.entries(part.questions).flatMap(([id, question]) => questionLines(id, question)),
  ].join("\n");

/** Deterministic display text for a Decision result, used by copy. */
export const summarizeDecisionOutput = (part: DecisionOutputPart): string =>
  [
    `Decision result from model ${part.model}. Probabilities are uncalibrated model outputs and the decision model gave no reasoning.`,
    ...Object.entries(part.answers).map(([id, answer]) => answerLine(id, answer)),
  ].join("\n");
