import { useCallback } from "react";
import {
  type DecisionExecutionSnapshot,
  type DecisionPairMessages,
  findSavedDecisionPair,
} from "@/features/chat/decision/decisionPairSave";
import { isSessionMutationGateClosed, runSerializedChatSave } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService, type SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";

export type DecisionPairSaveResult =
  | { status: "saved" }
  | { status: "blocked"; reason: "boundary-changed" | "mutation-gate" }
  | { status: "failed"; error: unknown };

interface UseChatFacadeDecisionSaveParams {
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  addMessage: (message: Message) => void;
  applyCanonicalMessage: (
    optimisticId: MessageId,
    message: NonNullable<SaveSessionResult>["saved_messages"][number],
  ) => void;
  onSessionSaved?: (result: SaveSessionResult) => void;
}

const persistDecisionPair = async ({
  snapshot,
  pair,
  isBoundaryCurrent,
  applyCanonicalMessage,
  onSessionSaved,
}: {
  snapshot: DecisionExecutionSnapshot;
  pair: DecisionPairMessages;
  isBoundaryCurrent: () => boolean;
  applyCanonicalMessage: UseChatFacadeDecisionSaveParams["applyCanonicalMessage"];
  onSessionSaved: UseChatFacadeDecisionSaveParams["onSessionSaved"];
}): Promise<DecisionPairSaveResult> => {
  try {
    const result = await runSerializedChatSave(snapshot.boundaryKey, () =>
      chatSessionService.saveSession([...snapshot.branchMessages, pair.user, pair.assistant], snapshot.sessionId),
    );
    const saved = findSavedDecisionPair(pair, result?.saved_messages);
    if (!saved || !result?.session?.id) {
      return { status: "failed", error: new Error("DECISION_PAIR_READBACK_MISMATCH") };
    }
    if (isBoundaryCurrent()) {
      if (pair.user.id) applyCanonicalMessage(pair.user.id, saved.user);
      if (pair.assistant.id) applyCanonicalMessage(pair.assistant.id, saved.assistant);
    }
    onSessionSaved?.(result);
    return { status: "saved" };
  } catch (error) {
    return { status: "failed", error };
  }
};

/**
 * Saves one Decision request/result pair through the existing batch save transaction. The pair keeps its
 * captured parent and stable IDs, so a repeated call after an ambiguous failure is adopted by the backend's
 * payload-identity check instead of creating a duplicate.
 */
export const useChatFacadeDecisionSave = ({
  isTempMode,
  currentSessionId,
  addMessage,
  applyCanonicalMessage,
  onSessionSaved,
}: UseChatFacadeDecisionSaveParams) => {
  const currentBoundaryKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
  const currentBoundaryKeyRef = useLatestRef(currentBoundaryKey);

  return useCallback(
    async (
      snapshot: DecisionExecutionSnapshot,
      pair: DecisionPairMessages,
      options: { insertLocally: boolean },
    ): Promise<DecisionPairSaveResult> => {
      const isBoundaryCurrent = () => currentBoundaryKeyRef.current === snapshot.boundaryKey;
      if (!isBoundaryCurrent()) return { status: "blocked", reason: "boundary-changed" };
      if (snapshot.sessionId !== undefined && isSessionMutationGateClosed(snapshot.sessionId)) {
        return { status: "blocked", reason: "mutation-gate" };
      }
      if (options.insertLocally) {
        addMessage(pair.user);
        addMessage(pair.assistant);
      }
      if (snapshot.isTempMode) return { status: "saved" };
      return persistDecisionPair({ snapshot, pair, isBoundaryCurrent, applyCanonicalMessage, onSessionSaved });
    },
    [addMessage, applyCanonicalMessage, onSessionSaved, currentBoundaryKeyRef],
  );
};
