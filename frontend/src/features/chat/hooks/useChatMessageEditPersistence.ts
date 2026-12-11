import { flattenChatTree } from "@/features/chat/messages/tree";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { runSerializedChatSave } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import type { SaveSessionResult } from "../sessions/chatSessionService";
import type { MessageActionCallbacks, MessageActionDependencies } from "./useChatMessageActionsTypes";
import { applySavedCanonicalMessage } from "./useChatMessageActionsUtils";
import { applySavedCanonicalMessages } from "./useChatMessageEditCopyUtils";

interface CreateSaveEditedMessageOptions {
  callbacks: MessageActionCallbacks;
  deps: MessageActionDependencies;
  handleError: (error: unknown, fallbackMessage: string) => unknown;
  errorMessage: string;
  onInvalidCanonicalResponse?: () => void;
}

export interface SaveEditedMessageResult {
  messageId: MessageId;
  message: Message;
  afterSave?: () => void;
  persistenceEvidence?: ReturnType<typeof createMutationResponsePersistenceEvidence>;
}

// Same-tab history replacement ownership for a user-message save response.
// Save-only actions own the terminal visible result, so their save response may
// replace the same-tab canonical history. Stream-backed actions only feed the
// canonical user identity into the next stream request; the pending assistant
// stream owns the visible branch, so their save response must not replace it.
export const SAVED_USER_MESSAGE_HISTORY_OWNERSHIP = {
  SAVE_ONLY_TERMINAL: "save-only-terminal",
  STREAM_REQUEST_INPUT: "stream-request-input",
} as const;

export type SavedUserMessageHistoryOwnership =
  (typeof SAVED_USER_MESSAGE_HISTORY_OWNERSHIP)[keyof typeof SAVED_USER_MESSAGE_HISTORY_OWNERSHIP];

const createAfterSave = (
  historyOwnership: SavedUserMessageHistoryOwnership,
  result: SaveSessionResult,
  onSessionSaved?: (result: SaveSessionResult) => void,
): (() => void) | undefined =>
  historyOwnership === SAVED_USER_MESSAGE_HISTORY_OWNERSHIP.SAVE_ONLY_TERMINAL && onSessionSaved
    ? () => onSessionSaved(result)
    : undefined;

const applyEditedCanonicalBatch = (
  requestedMessages: readonly Message[],
  savedMessages: NonNullable<SaveSessionResult>["saved_messages"] | undefined,
  deps: MessageActionDependencies,
  callbacks: MessageActionCallbacks,
  onInvalidCanonicalResponse?: () => void,
): Message | null => {
  if (requestedMessages.length === 1) {
    return applySavedCanonicalMessage(requestedMessages[0]!, savedMessages, callbacks.applyCanonicalMessage);
  }
  const canonicalMessages = applySavedCanonicalMessages(
    requestedMessages,
    savedMessages,
    new Set(flattenChatTree(deps.chatTree).flatMap((message) => (message.id ? [message.id] : []))),
    callbacks.applyCanonicalMessage,
  );
  if (!canonicalMessages) {
    onInvalidCanonicalResponse?.();
    throw new Error("EDIT_CANONICAL_RESPONSE_INVALID");
  }
  return canonicalMessages[0] ?? null;
};

export const createSaveEditedMessage = ({
  callbacks,
  deps,
  handleError,
  errorMessage,
  onInvalidCanonicalResponse,
}: CreateSaveEditedMessageOptions) => {
  return async (
    siblingMessage: Message,
    originalMessage: Message,
    historyOwnership: SavedUserMessageHistoryOwnership,
    copiedDescendants: readonly Message[] = [],
  ): Promise<SaveEditedMessageResult | null> => {
    const requestedSessionId = deps.currentSessionId;
    if (!requestedSessionId) {
      return null;
    }
    const requestedBoundaryKey = createSessionChatBoundaryKey(requestedSessionId);
    try {
      const requestedMessages = [siblingMessage, ...copiedDescendants];
      const updatedMessages = [...deps.messages, ...requestedMessages];
      const result = await runSerializedChatSave(requestedBoundaryKey, () =>
        chatSessionService.saveSession(updatedMessages, requestedSessionId),
      );
      if (deps.getCurrentBoundaryKey() !== requestedBoundaryKey) {
        return null;
      }
      const savedMessage = applyEditedCanonicalBatch(
        requestedMessages,
        result?.saved_messages,
        deps,
        callbacks,
        onInvalidCanonicalResponse,
      );
      const afterSave = createAfterSave(historyOwnership, result, deps.onSessionSaved);
      if (!savedMessage?.id) {
        return null;
      }
      return {
        messageId: savedMessage.id,
        message: savedMessage,
        afterSave,
        persistenceEvidence: result?.session?.revision
          ? createMutationResponsePersistenceEvidence({
              sessionId: requestedSessionId,
              revision: result.session.revision,
              step: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
              messageId: savedMessage.id,
            })
          : undefined,
      };
    } catch (error) {
      handleError(error, errorMessage);
      [...copiedDescendants].reverse().forEach((message) => {
        if (message.id) callbacks.removeMessage(message.id);
      });
      if (siblingMessage.id) {
        callbacks.removeMessage(siblingMessage.id);
      }
      callbacks.setActiveMessageId(originalMessage.id ?? null);
      return null;
    }
  };
};
