import { useCallback, useState } from "react";
import { useParams } from "react-router";
import { type ChatBoundaryKey, parseSessionId, type SessionId } from "@/types/semantic-types.gen";
import { CHAT_BOUNDARY_KEYS, createChatBoundaryKeyForSessionState } from "../shared/chatBoundaryKey";

export const useChatRouteSessionId = () => {
  // lint: primitive-type-exempt - route param boundary, parsed immediately below
  const { id: rawSessionId } = useParams<{ id: string }>();
  return rawSessionId ? parseSessionId(rawSessionId) : undefined;
};

interface ComposerScopeState {
  readonly routeScopeKey: ChatBoundaryKey;
  readonly sessionScopeKey: ChatBoundaryKey;
  readonly promotedSessionId: SessionId | undefined;
}

const advanceComposerScope = (
  { sessionScopeKey, promotedSessionId }: ComposerScopeState,
  routeScopeKey: ChatBoundaryKey,
  routeSessionId: SessionId | undefined,
): ComposerScopeState => {
  if (promotedSessionId && promotedSessionId === routeSessionId) {
    return { routeScopeKey, sessionScopeKey, promotedSessionId };
  }
  const isLeavingPromotedSession = routeScopeKey === CHAT_BOUNDARY_KEYS.new && promotedSessionId;
  return {
    routeScopeKey,
    sessionScopeKey: isLeavingPromotedSession
      ? sessionScopeKey === CHAT_BOUNDARY_KEYS.new
        ? CHAT_BOUNDARY_KEYS.empty
        : CHAT_BOUNDARY_KEYS.new
      : routeScopeKey,
    promotedSessionId: undefined,
  };
};

/** Owns in-memory composer scope across route changes and initial session creation. */
export const useChatComposerScope = (routeSessionId: SessionId | undefined, isTempMode: boolean) => {
  const routeScopeKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId: routeSessionId });
  // State, not refs: React drops the updates of a discarded render, but not its ref writes.
  const [scope, setScope] = useState<ComposerScopeState>({
    routeScopeKey,
    sessionScopeKey: routeScopeKey,
    promotedSessionId: undefined,
  });

  if (scope.routeScopeKey !== routeScopeKey) {
    setScope(advanceComposerScope(scope, routeScopeKey, routeSessionId));
  }

  const markSessionPromoted = useCallback(
    // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
    (sessionId: SessionId) => {
      if (!isTempMode) setScope((current) => ({ ...current, promotedSessionId: sessionId }));
    },
    [isTempMode],
  );

  return { sessionScopeKey: scope.sessionScopeKey, markSessionPromoted };
};
