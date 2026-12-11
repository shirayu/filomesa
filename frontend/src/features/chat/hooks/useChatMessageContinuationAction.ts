import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import type { ContinueMessageCommand } from "@/features/chat/messages/editing";
import { collectAncestorMessages } from "@/features/chat/messages/tree";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { createAssistantMessage, createTemporaryMessageId } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import type {
  MessageActionCallbacks,
  MessageActionDependencies,
  PersistedMessageActionResult,
} from "./useChatMessageActionsTypes";
import { buildContinuationRequest, buildContinuedAssistantMessage } from "./useChatMessageActionsUtils";
import {
  createNotifyingNoopResult,
  NOOP_NOTIFY_REASON,
  PERSISTED_ACTION_KIND,
  streamFinalStateToPersistedActionResult,
} from "./useChatPersistedActionOutcome";

const prepareAssistantContinuation = (
  command: ContinueMessageCommand,
  deps: MessageActionDependencies,
): {
  sourceMessage: Message;
  sourceContent: string;
  parentChatMessageId: MessageId;
  branchToParent: Message[];
  requestMessages: Message[];
} | null => {
  const { messageId, sourceMessage: sourceMessageOverride, editedContent } = command;
  const targetNode = deps.chatTree.nodeMap.get(messageId);
  const sourceMessage = sourceMessageOverride ?? targetNode?.message ?? null;
  if (sourceMessage?.role !== MESSAGE_ROLE.ASSISTANT || sourceMessage.id !== messageId) {
    return null;
  }

  const parentChatMessageId = sourceMessage.parent_chat_message_id;
  if (!parentChatMessageId) {
    return null;
  }

  const branchToParent = collectAncestorMessages(deps.chatTree, parentChatMessageId);
  if (branchToParent.length === 0) {
    return null;
  }

  const sourceContent = editedContent ?? extractDisplayText(sourceMessage);
  return {
    sourceMessage,
    sourceContent,
    parentChatMessageId,
    branchToParent,
    requestMessages: buildContinuationRequest(
      sourceMessage,
      sourceContent,
      branchToParent,
      deps.buildRequestMessages,
      deps.chatPromptConfig,
    ),
  };
};

const runPreparedAssistantContinuation = async (input: {
  deps: MessageActionDependencies;
  requestMessages: Message[];
  newMessageId: MessageId;
  sourceMessage: Message;
  sourceContent: string;
  messageId: MessageId;
  branchToParent: Message[];
  signal: AbortSignal;
  editedContent?: string;
  deleteSourceAfterContinue: boolean;
  clearProjection: () => void;
  removeTemporaryMessage: () => void;
}): Promise<PersistedMessageActionResult> => {
  const {
    deps,
    requestMessages,
    newMessageId,
    sourceMessage,
    sourceContent,
    messageId,
    branchToParent,
    signal,
    editedContent,
    deleteSourceAfterContinue,
    clearProjection,
    removeTemporaryMessage,
  } = input;
  try {
    const historyMessages = branchToParent.slice(0, -1);
    const parentMessage = branchToParent[branchToParent.length - 1];
    if (signal.aborted) {
      clearProjection();
      removeTemporaryMessage();
      return { status: "aborted" };
    }
    const finalState = await deps.executeAssistantStream(
      requestMessages,
      newMessageId,
      null,
      sourceContent,
      messageId,
      {
        kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.ASSISTANT_CONTINUE,
        messageId,
        mode: null,
      },
      {
        historyMessages,
        latestMessage: parentMessage,
        providerOnlyTrailingMessages: [
          { ...buildContinuedAssistantMessage(sourceMessage, sourceContent), id: newMessageId },
        ],
      },
      signal,
      {
        editedContent: editedContent ?? null,
        deleteSourceAfterContinue,
      },
      // Temp (sessionless) chats have no backend Stop/reconciliation to recover a
      // discarded partial, so Stop must commit what has already streamed to screen
      // instead of removing the temporary continuation and snapping the active
      // branch back to the source text. Persisted continuations keep discarding the
      // partial: their abort path is backend-driven and unaffected by this change.
      deps.isTempMode ? "commit-partial" : "discard-partial",
    );

    if (signal.aborted) {
      clearProjection();
      removeTemporaryMessage();
      return { status: "aborted" };
    }
    return streamFinalStateToPersistedActionResult({
      actionKind: PERSISTED_ACTION_KIND.CONTINUE_ASSISTANT,
      finalState,
      failureStep: PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
      expectedMessageIdByStep: { [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: newMessageId },
      expectedDeletedSourceMessageIdByStep: deleteSourceAfterContinue
        ? { [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: messageId }
        : undefined,
    });
  } catch (error) {
    clearProjection();
    removeTemporaryMessage();
    if (!signal.aborted) {
      throw error;
    }
    return { status: "aborted" };
  }
};

export const createContinueAssistantMessageAction =
  (callbacks: MessageActionCallbacks, deps: MessageActionDependencies) =>
  async ({
    messageId,
    editedContent,
    deleteSourceAfterContinue = false,
    signal,
    assistantEditContinuationProjectionToken,
    ...command
  }: ContinueMessageCommand): Promise<PersistedMessageActionResult> => {
    if (deps.isLoading || signal.aborted) {
      return signal.aborted ? { status: "aborted" } : createNotifyingNoopResult(NOOP_NOTIFY_REASON.BUSY);
    }

    const prepared = prepareAssistantContinuation({ ...command, messageId, editedContent, signal }, deps);
    if (!prepared) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.CONTINUE_PREPARE_FAILED);
    }
    const { sourceMessage, sourceContent, parentChatMessageId, branchToParent, requestMessages } = prepared;
    const newMessageId = createTemporaryMessageId();
    const newMessage = createAssistantMessage(newMessageId, parentChatMessageId);
    newMessage.parts = [{ type: "text", text: sourceContent }];
    newMessage.continuation_source_message_id = sourceMessage.id ?? null;

    if (signal.aborted) return { status: "aborted" };
    callbacks.addMessage(newMessage);
    const clearProjection = () => {
      if (!assistantEditContinuationProjectionToken) return;
      callbacks.clearAssistantEditContinuationProjection?.(assistantEditContinuationProjectionToken);
    };
    clearProjection();
    let removedTemporaryMessage = false;
    const removeTemporaryMessage = () => {
      if (removedTemporaryMessage) return;
      removedTemporaryMessage = true;
      callbacks.removeMessage(newMessageId);
    };

    return runPreparedAssistantContinuation({
      deps,
      requestMessages,
      newMessageId,
      sourceMessage,
      sourceContent,
      messageId,
      branchToParent,
      signal,
      clearProjection,
      removeTemporaryMessage,
      editedContent,
      deleteSourceAfterContinue,
    });
  };
