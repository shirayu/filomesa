import { Eraser, Loader2, RotateCcw, Send, Trash2, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { DecisionQuestionAddMenu } from "./DecisionForm";
import { draftHasInput } from "./decisionDraft";
import { DECISION_PHASE, type DecisionAction } from "./useDecisionAction";

const isWorkingPhase = (action: DecisionAction) =>
  action.phase === DECISION_PHASE.INFERRING || action.phase === DECISION_PHASE.SAVING;

export const DecisionPanelPhaseStatus = ({ action }: { action: DecisionAction }) => {
  const { t } = useTranslation();
  switch (action.phase) {
    case DECISION_PHASE.INFERRING:
      return (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          {t("chat.decision.status.inferring")}
        </p>
      );
    case DECISION_PHASE.SAVING:
      return (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          {t("chat.decision.status.saving")}
        </p>
      );
    case DECISION_PHASE.INFERENCE_FAILED:
      return (
        <Alert variant="destructive">
          <AlertDescription>{t("chat.decision.status.inferenceFailed")}</AlertDescription>
        </Alert>
      );
    case DECISION_PHASE.SAVE_FAILED:
    case DECISION_PHASE.SAVE_BLOCKED:
      return (
        <Alert variant="destructive">
          <AlertDescription>
            {action.phase === DECISION_PHASE.SAVE_FAILED
              ? t("chat.decision.status.saveFailed")
              : t("chat.decision.status.saveBlocked")}
          </AlertDescription>
        </Alert>
      );
    default:
      return null;
  }
};

export const DecisionPanelRunButton = ({
  action,
  blockedReason,
  onRun,
}: {
  action: DecisionAction;
  blockedReason: string | null;
  onRun: () => void;
}) => {
  const { t } = useTranslation();
  const isWorking = isWorkingPhase(action);
  return (
    <Button
      type="button"
      size="icon-lg"
      className="rounded-md"
      disabled={isWorking || action.isBusy || blockedReason !== null}
      title={blockedReason ?? t("chat.decision.run")}
      aria-label={t("chat.decision.run")}
      onClick={onRun}
    >
      {isWorking ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
    </Button>
  );
};

interface DecisionPanelActionsProps {
  action: DecisionAction;
  blockedReason: string | null;
  hasAttachments: boolean;
  attachMenu?: ReactNode;
  onRun: () => void;
  onClear: () => void;
}

export const DecisionPanelActions = ({
  action,
  blockedReason,
  hasAttachments,
  attachMenu,
  onRun,
  onClear,
}: DecisionPanelActionsProps) => {
  const { t } = useTranslation();
  const [confirmingClear, setConfirmingClear] = useState(false);
  const requestClear = () => {
    if (draftHasInput(action.draft) || hasAttachments) setConfirmingClear(true);
    else onClear();
  };
  const isWorking = isWorkingPhase(action);
  return (
    <div className="shrink-0 space-y-2">
      <DecisionPanelPhaseStatus action={action} />
      {blockedReason ? <p className="text-xs text-destructive">{blockedReason}</p> : null}
      {action.reuseImageCount > 0 ? (
        <p className="text-xs text-muted-foreground">
          {t("chat.decision.attachments.reused", { count: action.reuseImageCount })}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2" data-testid="decision-panel-actions">
        <div className="flex min-w-0 shrink items-center gap-1.5">
          {attachMenu}
          <DecisionQuestionAddMenu
            draft={action.draft}
            onDraftChange={action.setDraft}
            disabled={action.hasUnsavedResult || action.phase === DECISION_PHASE.INFERRING}
          />
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {action.hasUnsavedResult ? (
            <>
              <Button
                type="button"
                variant="destructive"
                size="icon-lg"
                disabled={isWorking}
                title={t("chat.decision.discardResult")}
                aria-label={t("chat.decision.discardResult")}
                onClick={action.discardResult}
              >
                <Trash2 className="h-5 w-5" />
              </Button>
              <Button
                type="button"
                size="icon-lg"
                className="rounded-md"
                disabled={isWorking}
                title={t("chat.decision.retrySave")}
                aria-label={t("chat.decision.retrySave")}
                onClick={() => void action.retrySave()}
              >
                <RotateCcw className="h-5 w-5" />
              </Button>
            </>
          ) : (
            <>
              <Button
                type="button"
                variant="ghost"
                size="icon-lg"
                disabled={isWorking}
                title={t("chat.decision.clearInputs")}
                aria-label={t("chat.decision.clearInputs")}
                onClick={requestClear}
              >
                <Eraser className="h-5 w-5" />
              </Button>
              <DecisionPanelRunButton action={action} blockedReason={blockedReason} onRun={onRun} />
            </>
          )}
        </div>
      </div>
      <IntentAlertDialog
        state={{ open: confirmingClear, onOpenChange: setConfirmingClear }}
        content={{
          intent: "warning",
          icon: TriangleAlert,
          title: t("chat.decision.clearConfirm.title"),
          description: t("chat.decision.clearConfirm.message"),
          cancelLabel: t("chat.decision.clearConfirm.cancel"),
        }}
        actions={{
          primary: {
            label: t("chat.decision.clearConfirm.confirm"),
            variant: "destructive",
            onClick: () => {
              setConfirmingClear(false);
              onClear();
            },
          },
        }}
      />
    </div>
  );
};
