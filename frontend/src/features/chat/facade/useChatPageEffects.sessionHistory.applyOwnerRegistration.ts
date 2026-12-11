import { useEffect, useRef } from "react";
import {
  type RuntimeHistoryApplyContext,
  registerRuntimeHistoryApplyOwner,
} from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  commitSettledHistoryForApplyOwner,
  type SessionHistoryApplyOwnerParams,
  type SessionHistoryApplyOwnerToken,
} from "./useChatPageEffects.sessionHistory.applyOwner";

type CurrentSessionHistoryApplyOwnerParams = Omit<SessionHistoryApplyOwnerParams, "sessionId" | "ownerToken">;

/** Keeps the mounted session identity attached to the mutable latest-render owner params. */
export const useSessionHistoryApplyOwner = (
  sessionId: SessionId | undefined,
  params: CurrentSessionHistoryApplyOwnerParams,
): void => {
  const ownerSessionIdRef = useRef<SessionId | undefined>(sessionId);
  const ownerTokenRef = useRef<SessionHistoryApplyOwnerToken>(Symbol("chat-history-apply-owner"));
  if (ownerSessionIdRef.current !== sessionId) {
    ownerSessionIdRef.current = sessionId;
    ownerTokenRef.current = Symbol("chat-history-apply-owner");
  }
  const ownerToken = ownerTokenRef.current;
  const applyOwnerParamsRef = useRef<SessionHistoryApplyOwnerParams>({ sessionId, ownerToken, ...params });
  applyOwnerParamsRef.current = { sessionId, ownerToken, ...params };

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
  }, [sessionId, ownerToken]);
};
