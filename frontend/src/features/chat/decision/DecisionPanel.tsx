import { ChevronDown, ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { DecisionForm } from "./DecisionForm";
import { DecisionPanelActions, DecisionPanelPhaseStatus, DecisionPanelRunButton } from "./DecisionPanelActions";
import { DECISION_PHASE, type DecisionAction } from "./useDecisionAction";

export interface DecisionPanelAttachments {
  imageCount: number;
  /** Every composer attachment, including ones that are not Decision inputs; clearing discards them all. */
  totalCount: number;
  /** Audio or text attachments are not Decision inputs and must be removed before running. */
  hasUnsupportedAttachment: boolean;
}

interface DecisionPanelProps {
  action: DecisionAction;
  attachments: DecisionPanelAttachments;
  attachMenu?: ReactNode;
  onRun: () => void;
  onClear?: () => void;
}

const useBlockedReason = (action: DecisionAction, attachments: DecisionPanelAttachments): string | null => {
  const { t } = useTranslation();
  const model = action.decisionModels.find((candidate) => candidate.id === action.draft.modelId);
  if (action.unavailableReason) return action.unavailableReason;
  if (action.isContentLoading) return t("chat.decision.loading");
  if (action.isModelUnavailable) return t("chat.decision.model.unavailable");
  if (attachments.hasUnsupportedAttachment) return t("chat.decision.attachments.unsupported");
  if (attachments.imageCount > 0 && model && model.capabilities?.image_input !== "supported") {
    return t("chat.decision.attachments.modelWithoutImages");
  }
  return null;
};

/** Failures, validation issues, blocked runs and unsaved results need the full panel to be acted on. */
const needsFullPanel = (action: DecisionAction, blockedReason: string | null): boolean =>
  action.issues.length > 0 ||
  action.hasUnsavedResult ||
  blockedReason !== null ||
  action.phase === DECISION_PHASE.INFERENCE_FAILED ||
  action.phase === DECISION_PHASE.SAVE_FAILED ||
  action.phase === DECISION_PHASE.SAVE_BLOCKED;

/**
 * Collapse is tied to the draft it was made for. A collapsed panel cannot edit the draft, so any new draft
 * (reuse, clear, navigation, model change) is an external change and shows the panel again without an effect.
 * A successful save collapses the panel so the result stays visible above the composer.
 */
const useCollapsedPanel = (action: DecisionAction, blockedReason: string | null) => {
  const [collapsedFor, setCollapsedFor] = useState<DecisionAction["draft"] | null>(null);
  const previousPhase = useRef(action.phase);
  const { phase, draft, hasUnsavedResult } = action;
  useEffect(() => {
    const saved = previousPhase.current === DECISION_PHASE.SAVING && phase === DECISION_PHASE.IDLE;
    previousPhase.current = phase;
    if (saved && !hasUnsavedResult) setCollapsedFor(draft);
  }, [phase, draft, hasUnsavedResult]);
  const collapsed = collapsedFor === draft && !needsFullPanel(action, blockedReason);
  return { collapsed, setCollapsed: (next: boolean) => setCollapsedFor(next ? draft : null) };
};

const PanelHeader = ({
  action,
  collapsed,
  onToggle,
}: {
  action: DecisionAction;
  collapsed: boolean;
  onToggle: () => void;
}) => {
  const { t } = useTranslation();
  const Chevron = collapsed ? ChevronRight : ChevronDown;
  return (
    <button
      type="button"
      className="flex min-w-0 flex-1 items-center gap-2 text-left"
      aria-expanded={!collapsed}
      aria-controls="decision-panel-body"
      aria-label={collapsed ? t("chat.decision.expand") : t("chat.decision.collapse")}
      title={collapsed ? t("chat.decision.expand") : t("chat.decision.collapse")}
      onClick={onToggle}
    >
      <Chevron className="h-4 w-4 shrink-0" />
      {collapsed ? (
        <span className="truncate text-xs text-muted-foreground">
          {t("chat.decision.collapsedSummary", { count: action.draft.questions.length })}
        </span>
      ) : null}
    </button>
  );
};

const PanelBody = ({ action, attachments, attachMenu, onRun, onClear }: DecisionPanelProps) => {
  const blockedReason = useBlockedReason(action, attachments);
  const { collapsed, setCollapsed } = useCollapsedPanel(action, blockedReason);
  return (
    <>
      <div className="flex shrink-0 items-center gap-2">
        <PanelHeader action={action} collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />
        {collapsed ? (
          <>
            <DecisionPanelPhaseStatus action={action} />
            <DecisionPanelRunButton action={action} blockedReason={blockedReason} onRun={onRun} />
          </>
        ) : null}
      </div>
      <div
        id="decision-panel-body"
        hidden={collapsed}
        className="min-h-0 flex-1 space-y-3 overflow-y-auto"
        data-testid="decision-panel-scroll"
      >
        <DecisionForm
          draft={action.draft}
          onDraftChange={action.setDraft}
          decisionModels={action.decisionModels}
          modelCatalogStatus={action.modelCatalogStatus}
          issues={action.issues}
          disabled={action.hasUnsavedResult || action.phase === DECISION_PHASE.INFERRING}
        />
      </div>
      {collapsed ? null : (
        <DecisionPanelActions
          action={action}
          blockedReason={blockedReason}
          hasAttachments={attachments.totalCount > 0 || action.reuseImageCount > 0}
          attachMenu={attachMenu}
          onRun={onRun}
          onClear={onClear ?? (() => undefined)}
        />
      )}
    </>
  );
};

/**
 * The Decision composer body: shown in place of the chat input and actions when the session is a Decision
 * session, so chat parameters, reasoning, context usage and chat sending are not reachable from it.
 * Only the form scrolls; the footer with Run and Clear stays in view however many questions are added.
 */
export const DecisionPanel = (props: DecisionPanelProps) => {
  const { t } = useTranslation();
  return (
    <section
      aria-label={t("chat.decision.title")}
      className="flex max-h-[50vh] flex-col gap-3 p-1"
      data-testid="decision-panel"
    >
      <PanelBody {...props} />
    </section>
  );
};
