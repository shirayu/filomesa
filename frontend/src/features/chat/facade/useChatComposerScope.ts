import { useCallback, useMemo, useRef, useState } from "react";
import { useParams } from "react-router";
import { parseSessionId, type SessionId } from "@/types/semantic-types.gen";
import { CHAT_BOUNDARY_KEYS, createChatBoundaryKeyForSessionState } from "../shared/chatBoundaryKey";

export const useChatRouteSessionId = () => {
  // lint: primitive-type-exempt - route param boundary, parsed immediately below
  const { id: rawSessionId } = useParams<{ id: string }>();
  return useMemo(() => (rawSessionId ? parseSessionId(rawSessionId) : undefined), [rawSessionId]);
};

/** Owns in-memory composer scope across route changes and initial session creation. */
export const useChatComposerScope = (routeSessionId: SessionId | undefined, isTempMode: boolean) => {
  const [sessionScopeKey, setSessionScopeKey] = useState(() =>
    createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId: routeSessionId }),
  );
  const promotedSessionId = useRef<SessionId | undefined>(undefined);
  const routeScopeKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId: routeSessionId });

  if (sessionScopeKey !== routeScopeKey) {
    const isInitialSavePromotion =
      sessionScopeKey === CHAT_BOUNDARY_KEYS.new &&
      routeSessionId !== undefined &&
      promotedSessionId.current === routeSessionId;
    if (!isInitialSavePromotion) {
      promotedSessionId.current = undefined;
      setSessionScopeKey(routeScopeKey);
    }
  }

  const markSessionPromoted = useCallback((sessionId: SessionId) => {
    promotedSessionId.current = sessionId;
  }, []);

  return { sessionScopeKey, markSessionPromoted };
};
