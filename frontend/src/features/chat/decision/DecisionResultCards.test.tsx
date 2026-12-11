import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildTokenCount } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { DecisionInputCard, DecisionOutputCard } from "./DecisionResultCards";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, values?: Record<string, unknown>) => (values ? `${key}:${JSON.stringify(values)}` : key),
  }),
}));

const model = trustedWireModelId("llama/decider");
const usage = { input_tokens: buildTokenCount(12), output_tokens: buildTokenCount(0) };

const questions: DecisionInputPart["questions"] = {
  kind: {
    type: "choice",
    instructions: "What is wrong?",
    options: [
      { name: "damage", description: "" },
      { name: "delay", description: "" },
    ],
  },
  quality: { type: "score", instructions: "How good?", criteria: ["poor", "fair", "good"] },
  refund: { type: "noul", instructions: "Refund?" },
};

describe("DecisionOutputCard", () => {
  const part: DecisionOutputPart = {
    type: "decision_output",
    model,
    answers: {
      kind: { type: "choice", choice: "damage", probabilities: { damage: 0.8, delay: 0.2 } },
      quality: {
        type: "score",
        score: 1.4,
        legend: ["poor", "fair", "good"],
        probabilities: [0.1, 0.4, 0.5],
      },
      refund: { type: "noul", noul: 0.91 },
    },
    usage,
  };

  it("shows each typed answer with its values next to the question it answers", () => {
    render(<DecisionOutputCard part={part} questions={questions} />);

    const [choice, score, noul] = screen.getAllByTestId("decision-answer");
    expect(within(choice).getByText("What is wrong?", { exact: false })).toBeInTheDocument();
    expect(within(choice).getByText("damage", { selector: "span.font-semibold" })).toBeInTheDocument();
    expect(within(choice).getByText("80.0%")).toBeInTheDocument();
    expect(within(choice).getByText("20.0%")).toBeInTheDocument();
    expect(within(score).getByText("1.40")).toBeInTheDocument();
    expect(within(score).getByText("0 - poor")).toBeInTheDocument();
    expect(within(score).getByText("50.0%")).toBeInTheDocument();
    expect(within(noul).getAllByText("91.0%").length).toBeGreaterThan(0);
  });

  it("lists choice options from most to least likely regardless of stored key order", () => {
    const reordered: DecisionOutputPart = {
      ...part,
      answers: { kind: { type: "choice", choice: "damage", probabilities: { delay: 0.2, damage: 0.8 } } },
    };
    render(<DecisionOutputCard part={reordered} questions={questions} />);

    const [choice] = screen.getAllByTestId("decision-answer");
    const percents = within(choice)
      .getAllByText(/^\d+\.\d%$/)
      .map((node) => node.textContent);
    expect(percents).toEqual(["80.0%", "20.0%"]);
  });

  it("names the model and states that probabilities are not calibrated confidence", () => {
    render(<DecisionOutputCard part={part} questions={questions} />);

    expect(screen.getByText("llama/decider")).toBeInTheDocument();
    expect(screen.getByText("chat.decision.result.disclaimer")).toBeInTheDocument();
  });

  it("falls back to the question id when the paired request is unavailable", () => {
    render(<DecisionOutputCard part={part} />);

    expect(screen.getByText("kind")).toBeInTheDocument();
  });
});

describe("DecisionInputCard", () => {
  it("shows the model, the state and every question", () => {
    const part: DecisionInputPart = {
      type: "decision_input",
      model,
      state: JSON.stringify({ ticket: 7 }, null, 2),
      questions,
    };

    render(<DecisionInputCard part={part} />);

    expect(screen.getByText("llama/decider")).toBeInTheDocument();
    expect(screen.getByText(/"ticket": 7/)).toBeInTheDocument();
    expect(screen.getByText("What is wrong?")).toBeInTheDocument();
    expect(screen.getByText("Refund?")).toBeInTheDocument();
  });
});
