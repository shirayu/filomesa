import { ArrowDown, CheckCircle2, Loader2, RotateCcw, TriangleAlert, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { InlineNotice } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import type { PendingRemotePresentationApplyResult } from "@/features/chat/facade/remotePresentationApply";
import type { RemotePresentationUnsafeReasonKind } from "@/features/chat/facade/remotePresentationContract";
import type { RemotePresentationDebugInfo } from "@/features/chat/facade/remotePresentationDebug";

export interface RemoteChangeIndicatorProps {
  onApply: () => Promise<PendingRemotePresentationApplyResult>;
  debugInfo?: RemotePresentationDebugInfo;
}

type RemoteChangeIndicatorState = "idle" | "applying" | PendingRemotePresentationApplyResult;
type RemoteChangeIndicatorStatus = "idle" | "applying" | PendingRemotePresentationApplyResult["status"];

const unsafeReasonDescription = (t: (key: string) => string, reason: RemotePresentationUnsafeReasonKind) => {
  switch (reason) {
    case "in-flight-stream":
      return t("chat.remoteChange.unsafe.inFlightStream");
    case "in-flight-persisted-mutation":
      return t("chat.remoteChange.unsafe.inFlightPersistedMutation");
    case "dirty-optimistic":
      return t("chat.remoteChange.unsafe.dirtyOptimistic");
    case "message-edit-draft":
      return t("chat.remoteChange.unsafe.messageEditDraft");
    case "just-finished-awaiting-reconciliation":
      return t("chat.remoteChange.unsafe.justFinishedAwaitingReconciliation");
    default:
      return t("chat.remoteChange.unsafe.generic");
  }
};

const getStatus = (state: RemoteChangeIndicatorState): RemoteChangeIndicatorStatus => {
  if (typeof state === "string") return state;
  switch (state.status) {
    case "applied":
    case "title-only-applied":
    case "stale":
    case "unsafe":
    case "failed":
      return state.status;
    default:
      return "failed";
  }
};

interface RemoteChangeIndicatorPresentation {
  readonly variant: "warning" | "error" | "success";
  readonly icon: typeof ArrowDown;
  readonly title: string;
  readonly description: string;
  readonly unsafeDescription: string | null;
  readonly actionLabel: string | null;
  readonly actionIcon: typeof ArrowDown | null;
  readonly isApplying: boolean;
}

const getPresentation = (
  t: (key: string) => string,
  state: RemoteChangeIndicatorState,
): RemoteChangeIndicatorPresentation => {
  const status = getStatus(state);
  switch (status) {
    case "idle":
      return {
        variant: "warning",
        icon: ArrowDown,
        title: t("chat.remoteChange.pendingTitle"),
        description: t("chat.remoteChange.pendingDescription"),
        unsafeDescription: null,
        actionLabel: t("chat.remoteChange.apply"),
        actionIcon: null,
        isApplying: false,
      };
    case "applying":
      return {
        variant: "warning",
        icon: Loader2,
        title: t("chat.remoteChange.applyingTitle"),
        description: t("chat.remoteChange.applyingDescription"),
        unsafeDescription: null,
        actionLabel: t("chat.remoteChange.applying"),
        actionIcon: Loader2,
        isApplying: true,
      };
    case "applied":
    case "title-only-applied":
      return {
        variant: "success",
        icon: CheckCircle2,
        title: t("chat.remoteChange.appliedTitle"),
        description: t("chat.remoteChange.appliedDescription"),
        unsafeDescription: null,
        actionLabel: null,
        actionIcon: null,
        isApplying: false,
      };
    case "stale":
      return {
        variant: "warning",
        icon: TriangleAlert,
        title: t("chat.remoteChange.staleTitle"),
        description: t("chat.remoteChange.staleDescription"),
        unsafeDescription: null,
        actionLabel: t("chat.remoteChange.retry"),
        actionIcon: RotateCcw,
        isApplying: false,
      };
    case "unsafe": {
      const unsafeReasonKind =
        typeof state === "object" && state.status === "unsafe" ? state.unsafeReasonKind : undefined;
      return {
        variant: "warning",
        icon: TriangleAlert,
        title: t("chat.remoteChange.unsafeTitle"),
        description: t("chat.remoteChange.unsafeDescription"),
        unsafeDescription: unsafeReasonKind
          ? unsafeReasonDescription(t, unsafeReasonKind)
          : t("chat.remoteChange.unsafe.generic"),
        actionLabel: t("chat.remoteChange.retry"),
        actionIcon: RotateCcw,
        isApplying: false,
      };
    }
    case "failed":
      return {
        variant: "error",
        icon: XCircle,
        title: t("chat.remoteChange.failedTitle"),
        description: t("chat.remoteChange.failedDescription"),
        unsafeDescription: null,
        actionLabel: t("chat.remoteChange.retry"),
        actionIcon: RotateCcw,
        isApplying: false,
      };
  }
};

/**
 * Tab-local, non-persistent indicator for a pending remote settled snapshot. Its only source of
 * truth is the settled-snapshot comparison the caller already performed; it never gates mutations
 * or proves canonical state.
 */
export const RemoteChangeIndicator = ({ onApply, debugInfo }: RemoteChangeIndicatorProps) => {
  const { t } = useTranslation();
  const [state, setState] = useState<RemoteChangeIndicatorState>("idle");
  const applyingRef = useRef(false);
  const presentation = getPresentation(t, state);

  const handleApply = async () => {
    if (applyingRef.current) return;
    applyingRef.current = true;
    setState("applying");
    try {
      setState(await onApply());
    } catch {
      setState({ status: "failed" });
    } finally {
      applyingRef.current = false;
    }
  };

  return (
    <div
      data-testid="remote-change-indicator"
      role="status"
      aria-live="polite"
      aria-busy={presentation.isApplying}
      className="px-2 pb-2 md:px-3"
    >
      <InlineNotice
        variant={presentation.variant}
        density="compact"
        title={presentation.title}
        icon={presentation.icon}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-col gap-1">
            <span>{presentation.description}</span>
            {presentation.unsafeDescription ? <span>{presentation.unsafeDescription}</span> : null}
          </div>
          {presentation.actionLabel ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void handleApply()}
              disabled={presentation.isApplying}
              aria-busy={presentation.isApplying}
            >
              {presentation.actionIcon ? (
                <presentation.actionIcon className={presentation.isApplying ? "animate-spin" : undefined} />
              ) : null}
              {presentation.actionLabel}
            </Button>
          ) : null}
        </div>
        {import.meta.env.DEV && debugInfo ? (
          <details className="mt-2 text-xs" data-testid="remote-change-debug">
            <summary className="cursor-pointer">Debug details</summary>
            <pre className="mt-1 overflow-auto whitespace-pre-wrap">{JSON.stringify(debugInfo, null, 2)}</pre>
          </details>
        ) : null}
      </InlineNotice>
    </div>
  );
};
