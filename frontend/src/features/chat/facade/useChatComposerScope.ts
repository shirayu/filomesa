import { useCallback, useRef, useState } from "react";
import { useParams } from "react-router";
import { parseSessionId, type SessionId } from "@/types/semantic-types.gen";
import { CHAT_BOUNDARY_KEYS, createChatBoundaryKeyForSessionState } from "../shared/chatBoundaryKey";

export const useChatRouteSessionId = () => {
  // lint: primitive-type-exempt - route param boundary, parsed immediately below
  const { id: rawSessionId } = useParams<{ id: string }>();
  return rawSessionId ? parseSessionId(rawSessionId) : undefined;
};

/** Owns in-memory composer scope across route changes and initial session creation. */
export const useChatComposerScope = (routeSessionId: SessionId | undefined, isTempMode: boolean) => {
  const routeScopeKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId: routeSessionId });
  const [sessionScopeKey, setSessionScopeKey] = useState(routeScopeKey);
  const lastRouteScopeKey = useRef(routeScopeKey);
  const promotedSessionId = useRef<SessionId | undefined>(undefined);

  if (lastRouteScopeKey.current !== routeScopeKey) {
    const promotedId = promotedSessionId.current;
    const isInitialSavePromotion = promotedId && promotedId === routeSessionId;
    const isLeavingPromotedSession = routeScopeKey === CHAT_BOUNDARY_KEYS.new && promotedId;
    lastRouteScopeKey.current = routeScopeKey;
    if (!isInitialSavePromotion) {
      promotedSessionId.current = undefined;
      setSessionScopeKey(
        isLeavingPromotedSession
          ? sessionScopeKey === CHAT_BOUNDARY_KEYS.new
            ? CHAT_BOUNDARY_KEYS.empty
            : CHAT_BOUNDARY_KEYS.new
          : routeScopeKey,
      );
    }
  }

  const markSessionPromoted = useCallback(
    (sessionId: SessionId) => {
      if (!isTempMode) promotedSessionId.current = sessionId;
    },
    [isTempMode],
  );

  return { sessionScopeKey, markSessionPromoted };
};
