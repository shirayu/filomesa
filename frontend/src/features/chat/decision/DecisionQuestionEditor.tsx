import { Plus } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  SYSTEM_ONE_MAX_CHOICE_OPTIONS,
  SYSTEM_ONE_MAX_SCORE_LEVELS,
  SYSTEM_ONE_MIN_SCORE_LEVELS,
  SYSTEM_ONE_QUESTION_TYPE,
} from "@/types/api/contracts.gen";
import { DecisionRemoveButton } from "./DecisionRemoveButton";
import {
  createDraftLevel,
  createDraftOption,
  type DraftIssue,
  type DraftQuestion,
  levelHasInput,
  optionHasInput,
  questionHasInput,
} from "./decisionDraft";
import { useDecisionLabels } from "./useDecisionLabels";

interface QuestionEditorProps {
  question: DraftQuestion;
  index: number;
  issues: DraftIssue[];
  canRemove: boolean;
  disabled: boolean;
  onChange: (next: DraftQuestion) => void;
  onRemove: () => void;
}

const replaceAt = <T,>(items: readonly T[], index: number, next: T): T[] =>
  items.map((item, itemIndex) => (itemIndex === index ? next : item));

const ChoiceFields = ({
  question,
  disabled,
  onChange,
}: {
  question: Extract<DraftQuestion, { kind: "choice" }>;
  disabled: boolean;
  onChange: (next: DraftQuestion) => void;
}) => {
  const { t } = useTranslation();
  return (
    <div className="space-y-2">
      {question.options.map((option, optionIndex) => (
        <div key={option.key} className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_2fr_auto]">
          <Input
            aria-label={t("chat.decision.choice.optionName", { number: optionIndex + 1 })}
            placeholder={t("chat.decision.choice.optionNamePlaceholder")}
            value={option.name}
            disabled={disabled}
            onChange={(event) =>
              onChange({
                ...question,
                options: replaceAt(question.options, optionIndex, { ...option, name: event.target.value }),
              })
            }
          />
          <Input
            aria-label={t("chat.decision.choice.optionDescription", { number: optionIndex + 1 })}
            placeholder={t("chat.decision.choice.optionDescriptionPlaceholder")}
            value={option.description}
            disabled={disabled}
            onChange={(event) =>
              onChange({
                ...question,
                options: replaceAt(question.options, optionIndex, { ...option, description: event.target.value }),
              })
            }
          />
          <DecisionRemoveButton
            label={t("chat.decision.choice.removeOption", { number: optionIndex + 1 })}
            disabled={disabled || question.options.length <= 2}
            hasInput={optionHasInput(option)}
            onRemove={() => onChange({ ...question, options: question.options.filter((_, i) => i !== optionIndex) })}
          />
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled || question.options.length >= SYSTEM_ONE_MAX_CHOICE_OPTIONS}
        onClick={() => onChange({ ...question, options: [...question.options, createDraftOption()] })}
      >
        <Plus className="mr-1 h-4 w-4" />
        {t("chat.decision.choice.addOption")}
      </Button>
    </div>
  );
};

const ScoreFields = ({
  question,
  disabled,
  onChange,
}: {
  question: Extract<DraftQuestion, { kind: "score" }>;
  disabled: boolean;
  onChange: (next: DraftQuestion) => void;
}) => {
  const { t } = useTranslation();
  return (
    <div className="space-y-2">
      {question.levels.map((level, levelIndex) => (
        <div key={level.key} className="grid grid-cols-[auto_1fr_auto] items-center gap-2">
          <span className="w-6 text-right text-sm tabular-nums text-muted-foreground">{levelIndex}</span>
          <Input
            aria-label={t("chat.decision.score.levelText", { level: levelIndex })}
            placeholder={t("chat.decision.score.levelPlaceholder", {
              min: SYSTEM_ONE_MIN_SCORE_LEVELS,
              max: SYSTEM_ONE_MAX_SCORE_LEVELS,
            })}
            value={level.text}
            disabled={disabled}
            onChange={(event) =>
              onChange({
                ...question,
                levels: replaceAt(question.levels, levelIndex, { ...level, text: event.target.value }),
              })
            }
          />
          <DecisionRemoveButton
            label={t("chat.decision.score.removeLevel", { level: levelIndex })}
            disabled={disabled || question.levels.length <= SYSTEM_ONE_MIN_SCORE_LEVELS}
            hasInput={levelHasInput(level)}
            onRemove={() => onChange({ ...question, levels: question.levels.filter((_, i) => i !== levelIndex) })}
          />
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={disabled || question.levels.length >= SYSTEM_ONE_MAX_SCORE_LEVELS}
        onClick={() => onChange({ ...question, levels: [...question.levels, createDraftLevel()] })}
      >
        <Plus className="mr-1 h-4 w-4" />
        {t("chat.decision.score.addLevel")}
      </Button>
    </div>
  );
};

const NoulFields = ({
  question,
  disabled,
  onChange,
}: {
  question: Extract<DraftQuestion, { kind: "noul" }>;
  disabled: boolean;
  onChange: (next: DraftQuestion) => void;
}) => {
  const { t } = useTranslation();
  return (
    <div className="space-y-2">
      <Input
        aria-label={t("chat.decision.noul.yesMeaning")}
        placeholder={t("chat.decision.noul.yesPlaceholder")}
        value={question.yesText}
        disabled={disabled}
        onChange={(event) => onChange({ ...question, yesText: event.target.value })}
      />
      <Input
        aria-label={t("chat.decision.noul.noMeaning")}
        placeholder={t("chat.decision.noul.noPlaceholder")}
        value={question.noText}
        disabled={disabled}
        onChange={(event) => onChange({ ...question, noText: event.target.value })}
      />
    </div>
  );
};

export const DecisionQuestionEditor = ({
  question,
  index,
  issues,
  canRemove,
  disabled,
  onChange,
  onRemove,
}: QuestionEditorProps) => {
  const { t } = useTranslation();
  const labels = useDecisionLabels();
  const instructionsFieldKey = useId();
  const own = issues.filter((issue) => issue.questionKey === question.key);
  return (
    <fieldset className="space-y-2 rounded-md border border-border p-3" disabled={disabled}>
      <legend className="px-1 text-sm font-medium">
        {t("chat.decision.question.legend", { number: index + 1, type: labels.questionType[question.kind] })}
      </legend>
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1 space-y-1">
          <Label htmlFor={instructionsFieldKey} className="sr-only">
            {t("chat.decision.question.instructions", { number: index + 1 })}
          </Label>
          <Textarea
            id={instructionsFieldKey}
            className="min-h-[60px]"
            placeholder={labels.instructionsPlaceholder[question.kind]}
            value={question.instructions}
            onChange={(event) => onChange({ ...question, instructions: event.target.value })}
          />
        </div>
        <DecisionRemoveButton
          label={t("chat.decision.question.remove", { number: index + 1 })}
          disabled={disabled || !canRemove}
          hasInput={questionHasInput(question)}
          onRemove={onRemove}
        />
      </div>
      {question.kind === SYSTEM_ONE_QUESTION_TYPE.CHOICE ? (
        <ChoiceFields question={question} disabled={disabled} onChange={onChange} />
      ) : null}
      {question.kind === SYSTEM_ONE_QUESTION_TYPE.SCORE ? (
        <ScoreFields question={question} disabled={disabled} onChange={onChange} />
      ) : null}
      {question.kind === SYSTEM_ONE_QUESTION_TYPE.NOUL ? (
        <NoulFields question={question} disabled={disabled} onChange={onChange} />
      ) : null}
      {own.length > 0 ? (
        <ul className="space-y-0.5 text-xs text-destructive" role="alert">
          {own.map((issue) => (
            <li key={issue.code}>{labels.issue[issue.code]}</li>
          ))}
        </ul>
      ) : null}
    </fieldset>
  );
};
