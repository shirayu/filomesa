import { ListPlus } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import {
  SYSTEM_ONE_MAX_QUESTIONS,
  SYSTEM_ONE_QUESTION_TYPE,
  type SystemOneQuestionType,
} from "@/types/api/contracts.gen";
import type { ModelResponse } from "@/types/api/types.gen";
import { DecisionQuestionEditor } from "./DecisionQuestionEditor";
import {
  createDraftQuestion,
  DECISION_STATE_FORMAT,
  type DecisionDraft,
  type DecisionStateFormat,
  DRAFT_ISSUE,
  type DraftIssue,
} from "./decisionDraft";
import { useDecisionLabels } from "./useDecisionLabels";

interface DecisionFormProps {
  draft: DecisionDraft;
  onDraftChange: (next: DecisionDraft) => void;
  decisionModels: ModelResponse[];
  modelCatalogStatus: "loading" | "error" | "empty" | "ready";
  issues: DraftIssue[];
  disabled: boolean;
}

const QUESTION_KINDS: SystemOneQuestionType[] = [
  SYSTEM_ONE_QUESTION_TYPE.CHOICE,
  SYSTEM_ONE_QUESTION_TYPE.SCORE,
  SYSTEM_ONE_QUESTION_TYPE.NOUL,
];
const STATE_FORMATS: DecisionStateFormat[] = [DECISION_STATE_FORMAT.TEXT, DECISION_STATE_FORMAT.JSON];

const ModelField = ({ draft, decisionModels, modelCatalogStatus, issues }: DecisionFormProps) => {
  const { t } = useTranslation();
  const modelIssue = issues.some((issue) => issue.code === DRAFT_ISSUE.MODEL_REQUIRED);
  const catalogMessage = {
    loading: t("chat.decision.model.loading"),
    error: t("chat.decision.model.loadError"),
    empty: t("chat.decision.model.empty"),
    ready: null,
  }[modelCatalogStatus];
  const selected = decisionModels.find((model) => model.id === draft.modelId);
  const needsNotice = catalogMessage !== null || (draft.modelId !== null && !selected) || modelIssue;
  // The shared header selector shows the chosen model; only problems are reported here.
  if (!needsNotice) return null;
  return (
    <div className="space-y-1" data-testid="decision-model-status">
      {catalogMessage ? <p className="text-sm text-muted-foreground">{catalogMessage}</p> : null}
      {modelCatalogStatus === "empty" || modelCatalogStatus === "error" ? (
        <div className="space-y-1 text-xs text-muted-foreground">
          <p>{t("chat.decision.model.requirement")}</p>
          <a
            className="underline underline-offset-2"
            href="https://github.com/mostlygeek/llama-swap/blob/main/docs/config.example.yaml"
            target="_blank"
            rel="noreferrer"
          >
            {t("chat.decision.model.configuration")}
          </a>
        </div>
      ) : null}
      {draft.modelId !== null && !selected ? (
        <p className="text-sm">{t("chat.decision.model.unavailableNamed", { model: draft.modelId })}</p>
      ) : null}
      {modelIssue ? <p className="text-xs text-destructive">{t("chat.decision.issues.modelRequired")}</p> : null}
    </div>
  );
};

const StateField = ({ draft, onDraftChange, issues, disabled }: DecisionFormProps) => {
  const { t } = useTranslation();
  const labels = useDecisionLabels();
  const stateFieldKey = useId();
  const stateIssues = issues.filter(
    (issue) => issue.code === DRAFT_ISSUE.STATE_REQUIRED || issue.code === DRAFT_ISSUE.STATE_INVALID_JSON,
  );
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor={stateFieldKey} className="text-xs text-muted-foreground">
          {t("chat.decision.state.label")}
        </Label>
        <RadioGroup
          className="flex gap-3"
          value={draft.stateFormat}
          disabled={disabled}
          aria-label={t("chat.decision.state.format")}
          onValueChange={(value) => {
            const format = STATE_FORMATS.find((candidate) => candidate === value);
            if (format) onDraftChange({ ...draft, stateFormat: format });
          }}
        >
          {STATE_FORMATS.map((format) => (
            <div key={format} className="flex items-center gap-2">
              <RadioGroupItem value={format} id={`${stateFieldKey}-${format}`} />
              <Label htmlFor={`${stateFieldKey}-${format}`}>{labels.stateFormat[format]}</Label>
            </div>
          ))}
        </RadioGroup>
      </div>
      <Textarea
        id={stateFieldKey}
        className="min-h-[96px] font-mono"
        placeholder={labels.statePlaceholder[draft.stateFormat]}
        value={draft.stateText}
        disabled={disabled}
        onChange={(event) => onDraftChange({ ...draft, stateText: event.target.value })}
      />
      {stateIssues.map((issue) => (
        <p key={issue.code} className="text-xs text-destructive" role="alert">
          {labels.issue[issue.code]}
        </p>
      ))}
    </div>
  );
};

const QuestionsField = ({ draft, onDraftChange, issues, disabled }: DecisionFormProps) => {
  const labels = useDecisionLabels();
  const listIssues = issues.filter(
    (issue) => issue.code === DRAFT_ISSUE.QUESTION_REQUIRED || issue.code === DRAFT_ISSUE.TOO_MANY_QUESTIONS,
  );
  return (
    <div className="space-y-2">
      {draft.questions.map((question, index) => (
        <DecisionQuestionEditor
          key={question.key}
          question={question}
          index={index}
          issues={issues}
          canRemove={draft.questions.length > 1}
          disabled={disabled}
          onChange={(next) =>
            onDraftChange({ ...draft, questions: draft.questions.map((item) => (item.key === next.key ? next : item)) })
          }
          onRemove={() =>
            onDraftChange({ ...draft, questions: draft.questions.filter((item) => item.key !== question.key) })
          }
        />
      ))}
      {listIssues.map((issue) => (
        <p key={issue.code} className="text-xs text-destructive" role="alert">
          {labels.issue[issue.code]}
        </p>
      ))}
    </div>
  );
};

interface DecisionQuestionAddMenuProps {
  draft: DecisionDraft;
  onDraftChange: (next: DecisionDraft) => void;
  disabled: boolean;
}

export const DecisionQuestionAddMenu = ({ draft, onDraftChange, disabled }: DecisionQuestionAddMenuProps) => {
  const { t } = useTranslation();
  const labels = useDecisionLabels();
  const atQuestionLimit = draft.questions.length >= SYSTEM_ONE_MAX_QUESTIONS;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-lg"
          disabled={disabled || atQuestionLimit}
          title={t("chat.decision.addQuestionMenu")}
          aria-label={t("chat.decision.addQuestionMenu")}
        >
          <ListPlus className="h-5 w-5" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start">
        {QUESTION_KINDS.map((kind) => (
          <DropdownMenuItem
            key={kind}
            onSelect={() => onDraftChange({ ...draft, questions: [...draft.questions, createDraftQuestion(kind)] })}
          >
            {labels.addQuestion[kind]}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
};

export const DecisionForm = (props: DecisionFormProps) => (
  <div className="space-y-4">
    <ModelField {...props} />
    <StateField {...props} />
    <QuestionsField {...props} />
  </div>
);
