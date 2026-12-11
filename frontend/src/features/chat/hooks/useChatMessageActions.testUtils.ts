import { vi } from "vitest";
import {
  assistantStreamPersistedMutationStepKind,
  createStreamMetadataPersistenceEvidence,
} from "@/features/chat/persistence/evidence";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildStreamPersistedStepEvidence, ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import {
  PERSISTED_MUTATION_CALLER_KIND,
  PERSISTED_MUTATION_STEP_KIND,
  PERSISTED_MUTATION_STREAM_KIND,
} from "@/types/api/contracts.gen";
import type { ChatMessageResponse, SaveChatSessionResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import type { MessageActionCallbacks, MessageActionDependencies } from "./useChatMessageActions";

export const makeMessage = (
  id: string,
  role: Message["role"],
  text: string,
  parentChatMessageId: string | null = null,
  index = 0,
): Message => ({
  id: testMessageId(id),
  role,
  parts: [{ type: "text", text }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: parentChatMessageId ? testMessageId(parentChatMessageId) : null,
  created_at: `2024-01-01T00:00:0${index}Z`,
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
});

export const finishedStreamState = {
  finalContent: "Done",
  finalReasoning: "",
  streamStatus: "finished" as const,
  streamErrorMessage: null,
  persistenceRequired: true,
  persistenceEvidence: createStreamMetadataPersistenceEvidence({
    sessionId: buildSessionId("session-1"),
    revision: trustedSessionRevision(2),
    step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    messageId: testMessageId("assistant-result"),
  }),
  persistenceEvidenceByStep: {
    [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
      step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      sessionId: buildSessionId("session-1"),
      sessionRevision: trustedSessionRevision(2),
      messageId: testMessageId("assistant-result"),
    }),
    [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
      step: PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
      sessionId: buildSessionId("session-1"),
      sessionRevision: trustedSessionRevision(2),
      messageId: testMessageId("assistant-result"),
      overrides: {
        caller_kind: PERSISTED_MUTATION_CALLER_KIND.CHAT_STREAM_CONTINUE_API,
        stream_kind: PERSISTED_MUTATION_STREAM_KIND.CONTINUATION,
      },
    }),
  },
  assistantMessagePayload: null,
};

const finishedStreamStateForAssistant = (
  assistantMessageId: MessageId,
  continuationSourceMessageId?: MessageId | null,
) => ({
  ...finishedStreamState,
  persistenceEvidence: createStreamMetadataPersistenceEvidence({
    sessionId: buildSessionId("session-1"),
    revision: trustedSessionRevision(2),
    step: assistantStreamPersistedMutationStepKind({ isContinuation: Boolean(continuationSourceMessageId) }),
    messageId: assistantMessageId,
    deletedSourceMessageId: continuationSourceMessageId ?? undefined,
  }),
  persistenceEvidenceByStep: {
    [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: {
      ...finishedStreamState.persistenceEvidenceByStep[PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
      message_id: assistantMessageId,
    },
    [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: {
      ...finishedStreamState.persistenceEvidenceByStep[PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST],
      message_id: assistantMessageId,
      deleted_source_message_id: continuationSourceMessageId ?? null,
    },
  },
});

export const failedStreamState = {
  finalContent: "",
  finalReasoning: "",
  streamStatus: "error" as const,
  streamErrorMessage: "stream failed",
  assistantMessagePayload: null,
};

const createSavedMessageResponse = ({ isStreaming: _isStreaming, ...message }: Message): ChatMessageResponse => message;

const createSaveSessionResponse = (messages: Message[]): SaveChatSessionResponse => ({
  session: {
    id: buildSessionId("session-1"),
    user_id: buildUserId("user-1"),
    title: null,
    created_at: "2024-01-01T00:00:00Z",
    last_activity: "2024-01-01T00:00:00Z",
    revision: trustedSessionRevision(3),
  },
  saved_message_count: messages.length,
  saved_messages: messages.map(createSavedMessageResponse),
});

export const setupUseChatMessageActionsTest = () => {
  vi.clearAllMocks();
  vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => createSaveSessionResponse(messages));
  const mockCallbacks: MessageActionCallbacks = {
    addMessage: vi.fn(),
    removeMessage: vi.fn(),
    updateMessageId: vi.fn(),
    applyCanonicalMessage: vi.fn(),
    setActiveMessageId: vi.fn(),
    setResendingMessageId: vi.fn(),
    setMessageOperationState: vi.fn(),
  };
  const treeBuilder = new ChatTreeBuilder();
  treeBuilder.addRoot({
    id: "user-1",
    role: "user",
    text: "Hello",
    created_at: "2024-01-01T00:00:00Z",
  });
  treeBuilder.addChild("user-1", {
    id: "assistant-1",
    role: "assistant",
    text: "Hi",
    created_at: "2024-01-01T00:00:01Z",
  });
  const mockDeps: MessageActionDependencies = {
    chatTree: treeBuilder.build(),
    messages: [
      makeMessage("user-1", "user", "Hello", null, 0),
      makeMessage("assistant-1", "assistant", "Hi", "user-1", 1),
    ],
    isLoading: false,
    isTempMode: false,
    hasUserMessageSubmittedAutomation: false,
    currentSessionId: buildSessionId("session-1"),
    getCurrentBoundaryKey: () => createSessionChatBoundaryKey(buildSessionId("session-1")),
    chatPromptConfig: null,
    executeAssistantStream: vi
      .fn()
      .mockImplementation((...args: Parameters<MessageActionDependencies["executeAssistantStream"]>) =>
        Promise.resolve(finishedStreamStateForAssistant(args[1], args[4])),
      ),
    buildRequestMessages: vi.fn((history: Message[], current: Message) => [...history, current]),
    deleteMessage: vi.fn(),
    triggerUserMessageSubmitted: vi.fn(),
    onSessionSaved: vi.fn(),
  };

  return { mockCallbacks, mockDeps };
};
