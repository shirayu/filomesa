import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { SYSTEM_ONE_QUESTION_TYPE } from "@/types/api/contracts.gen";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { findDecisionInput, findDecisionOutput } from "./decisionMessagePolicy";
import { useDecisionLabels } from "./useDecisionLabels";

type Answer = DecisionOutputPart["answers"][string];

const percent = (probability: number): string => `${(probability * 100).toFixed(1)}%`;

const ProbabilityBar = ({
  label,
  probability,
  emphasized,
}: {
  label: string;
  probability: number;
  emphasized?: boolean;
}) => (
  <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1">
    <span className={emphasized ? "min-w-0 break-words font-medium" : "min-w-0 break-words"}>{label}</span>
    <span className="tabular-nums text-muted-foreground">{percent(probability)}</span>
    <div className="col-span-2 h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
      <div
        className={emphasized ? "h-full bg-primary" : "h-full bg-primary/40"}
        style={{ width: `${Math.min(100, Math.max(0, probability * 100))}%` }}
      />
    </div>
  </div>
);

const AnswerBody = ({ answer }: { answer: Answer }) => {
  const { t } = useTranslation();
  switch (answer.type) {
    case SYSTEM_ONE_QUESTION_TYPE.CHOICE: {
      // Stored key order is not meaningful (JSONB reorders object keys), so present the most likely option first.
      const entries = Object.entries(answer.probabilities).sort(([, a], [, b]) => b - a);
      return (
        <div className="space-y-2">
          <p>
            <span className="text-muted-foreground">{t("chat.decision.result.selected")} </span>
            <span className="font-semibold">{answer.choice}</span>
          </p>
          {entries.map(([option, probability]) => (
            <ProbabilityBar
              key={option}
              label={option}
              probability={probability}
              emphasized={option === answer.choice}
            />
          ))}
        </div>
      );
    }
    case SYSTEM_ONE_QUESTION_TYPE.SCORE:
      return (
        <div className="space-y-2">
          <p>
            <span className="text-muted-foreground">{t("chat.decision.result.expectedLevel")} </span>
            <span className="font-semibold tabular-nums">{answer.score.toFixed(2)}</span>
            <span className="text-muted-foreground">
              {" "}
              {t("chat.decision.result.levelRange", { max: Math.max(0, answer.probabilities.length - 1) })}
            </span>
          </p>
          {answer.probabilities.map((probability, index) => (
            <ProbabilityBar
              // biome-ignore lint/suspicious/noArrayIndexKey: levels are positional and never reordered
              key={index}
              label={`${index} - ${answer.legend[index] ?? ""}`}
              probability={probability}
            />
          ))}
        </div>
      );
    case SYSTEM_ONE_QUESTION_TYPE.NOUL:
      return (
        <div className="space-y-2">
          <p>
            <span className="text-muted-foreground">{t("chat.decision.result.yesProbability")} </span>
            <span className="font-semibold tabular-nums">{percent(answer.noul)}</span>
          </p>
          <ProbabilityBar label={t("chat.decision.result.yes")} probability={answer.noul} emphasized />
        </div>
      );
  }
};

export const DecisionOutputCard = ({
  part,
  questions,
}: {
  part: DecisionOutputPart;
  /** Questions of the paired request, used to show what each answer responds to; absent when the pair is detached. */
  questions?: DecisionInputPart["questions"];
}) => {
  const { t } = useTranslation();
  const labels = useDecisionLabels();
  return (
    <section
      className="space-y-3 rounded-md border border-border bg-background/60 p-3 text-sm"
      aria-label={t("chat.decision.result.title")}
      data-testid="decision-output-card"
    >
      <header className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{t("chat.decision.result.title")}</h3>
        <Badge variant="outline">{part.model}</Badge>
        <span className="text-xs text-muted-foreground">
          {t("chat.decision.result.usage", { input: part.usage.input_tokens })}
        </span>
      </header>
      {Object.entries(part.answers).map(([id, answer]) => {
        const question = questions?.[id];
        return (
          <div key={id} className="space-y-1" data-testid="decision-answer">
            <p className="text-xs text-muted-foreground">
              {question ? `${labels.questionType[question.type]}: ${question.instructions}` : id}
            </p>
            <AnswerBody answer={answer} />
          </div>
        );
      })}
      <p className="text-xs text-muted-foreground">{t("chat.decision.result.disclaimer")}</p>
    </section>
  );
};

const StateText = ({ state }: { state: DecisionInputPart["state"] }) => (
  <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded bg-muted/60 p-2 text-xs">{state}</pre>
);

export const DecisionInputCard = ({ part }: { part: DecisionInputPart }) => {
  const { t } = useTranslation();
  const labels = useDecisionLabels();
  return (
    <section
      className="space-y-2 rounded-md border border-border bg-background/60 p-3 text-sm"
      aria-label={t("chat.decision.request.title")}
      data-testid="decision-input-card"
    >
      <header className="flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{t("chat.decision.request.title")}</h3>
        <Badge variant="outline">{part.model}</Badge>
      </header>
      <div className="space-y-1">
        <p className="text-xs text-muted-foreground">{t("chat.decision.request.state")}</p>
        <StateText state={part.state} />
      </div>
      <ul className="space-y-1">
        {Object.entries(part.questions).map(([id, question]) => (
          <li key={id} className="break-words">
            <span className="text-xs text-muted-foreground">{labels.questionType[question.type]}: </span>
            {question.instructions}
          </li>
        ))}
      </ul>
    </section>
  );
};

/** Renders the typed Decision parts of a message; renders nothing for ordinary messages. */
export const MessageDecisionCards = ({
  message,
  pairedInput,
}: {
  message: Message;
  pairedInput: DecisionInputPart | undefined;
}) => {
  const input = findDecisionInput(message);
  const output = findDecisionOutput(message);
  return (
    <>
      {input ? <DecisionInputCard part={input} /> : null}
      {output ? <DecisionOutputCard part={output} questions={pairedInput?.questions} /> : null}
    </>
  );
};
