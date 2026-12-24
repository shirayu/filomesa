import type { QueryClient } from "@tanstack/react-query";
import { triggerVisibleChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import type { PendingRemotePresentationSnapshot } from "./pendingRemotePresentationState";
import {
  type ApplyPendingRemotePresentationParams,
  applyPendingRemotePresentation,
  type PendingRemotePresentationApplyResult,
} from "./remotePresentationApply";

export interface ReconcilePendingRemotePresentationParams
  extends Omit<ApplyPendingRemotePresentationParams, "pendingSnapshot"> {
  pendingSnapshot: PendingRemotePresentationSnapshot | null;
  queryClient: QueryClient;
}

export const reconcilePendingRemotePresentation = async ({
  pendingSnapshot,
  currentSessionId,
  queryClient,
  ...applyParams
}: ReconcilePendingRemotePresentationParams): Promise<PendingRemotePresentationApplyResult> => {
  if (pendingSnapshot === null) {
    return { status: "stale" };
  }

  const result = applyPendingRemotePresentation({ pendingSnapshot, currentSessionId, ...applyParams });
  if (result.status !== "stale" || currentSessionId !== pendingSnapshot.sessionId) {
    return result;
  }

  try {
    await triggerVisibleChatHistoryReconciliation(queryClient, pendingSnapshot.sessionId);
  } catch {
    return { status: "failed" };
  }
  return result;
};
