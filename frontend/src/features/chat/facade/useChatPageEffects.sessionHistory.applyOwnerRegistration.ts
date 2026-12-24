import { useEffect, useState } from "react";
import {
  type RuntimeHistoryApplyContext,
  registerRuntimeHistoryApplyOwner,
} from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  commitSettledHistoryForApplyOwner,
  type SessionHistoryApplyOwnerParams,
  type SessionHistoryApplyOwnerToken,
} from "./useChatPageEffects.sessionHistory.applyOwner";

type CurrentSessionHistoryApplyOwnerParams = Omit<SessionHistoryApplyOwnerParams, "sessionId" | "ownerToken">;

const createOwner = (
  sessionId: SessionId | undefined,
): { readonly sessionId: SessionId | undefined; readonly token: SessionHistoryApplyOwnerToken } => ({
  sessionId,
  token: Symbol("chat-history-apply-owner"),
});

/** Keeps the mounted session identity attached to the mutable latest-render owner params. */
export const useSessionHistoryApplyOwner = (
  sessionId: SessionId | undefined,
  params: CurrentSessionHistoryApplyOwnerParams,
): void => {
  // State, not refs: a discarded render must not invalidate the displayed session's owner token.
  const [owner, setOwner] = useState(() => createOwner(sessionId));
  if (owner.sessionId !== sessionId) {
    setOwner(createOwner(sessionId));
  }
  const ownerToken = owner.token;
  const applyOwnerParamsRef = useLatestRef<SessionHistoryApplyOwnerParams>({ ...params, sessionId, ownerToken });

  useEffect(() => {
    if (sessionId === undefined) return;
    let active = true;
    const registeredOwnerToken = ownerToken;
    const unregister = registerRuntimeHistoryApplyOwner(sessionId, (payload, context: RuntimeHistoryApplyContext) => {
      const currentParams = applyOwnerParamsRef.current;
      if (!active || currentParams.sessionId !== sessionId || currentParams.ownerToken !== registeredOwnerToken) {
        return {
          accepted: false,
          rejectionReason: "stale",
          settledIdentity: context.settledIdentity,
          episodeGeneration: context.episodeGeneration,
        };
      }
      return commitSettledHistoryForApplyOwner(sessionId, payload, currentParams, context);
    });
    return () => {
      active = false;
      unregister();
    };
  }, [sessionId, ownerToken, applyOwnerParamsRef]);
};
