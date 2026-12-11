import type {
  BeforeStreamStartRequestSource,
  UserMessageSubmittedSourceInput,
} from "@/features/chat/automation/events";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatMessageResponse, ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import type { SaveSessionResult } from "../sessions/chatSessionService";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";
import type { StreamFinalState } from "./useChatStreaming.automation";

export interface MessageActionCallbacks {
  addMessage: (message: Message) => void;
  removeMessage: (messageId: MessageId) => void;
  clearAssistantEditContinuationProjection?: (operationToken: symbol) => void;
  updateMessageId: (oldId: MessageId, newId: MessageId) => void;
  applyCanonicalMessage: (optimisticId: MessageId, message: ChatMessageResponse) => void;
  setActiveMessageId: (messageId: MessageId | null) => void;
  setResendingMessageId: (messageId: MessageId | null) => void;
  setMessageOperationState: (state: MessageOperationState) => void;
}

export type MessageOperationState =
  | { type: "idle" }
  | { type: "regenerating"; messageId: MessageId }
  | { type: "continuing"; messageId: MessageId }
  | { type: "resending"; messageId: MessageId };

export type { PersistedMessageActionResult };

export interface MessageActionDependencies {
  chatTree: ChatTree;
  messages: Message[];
  activeMessageId?: MessageId | null;
  isLoading: boolean;
  isTempMode: boolean;
  hasUserMessageSubmittedAutomation: boolean;
  currentSessionId?: SessionId;
  getCurrentBoundaryKey: () => ChatBoundaryKey;
  chatPromptConfig?: ChatPromptConfig | null;
  executeAssistantStream: (
    requestMessages: Message[],
    assistantMessageId: MessageId,
    regeneratingSourceMessageId: MessageId | null | undefined,
    initialContent: string | undefined,
    continuationSourceMessageId: MessageId | null | undefined,
    requestSource: BeforeStreamStartRequestSource,
    requestBuilder: {
      historyMessages: Message[];
      latestMessage: Message;
      providerOnlyTrailingMessages?: Message[];
    },
    signal?: AbortSignal,
    continuationOptions?: {
      editedContent?: string | null;
      deleteSourceAfterContinue?: boolean;
    },
    abortPolicy?: "commit-partial" | "discard-partial",
  ) => Promise<StreamFinalState | null>;
  buildRequestMessages: (
    historyMessages: Message[],
    currentMessage: Message,
    promptConfig: ChatPromptConfig | null | undefined,
  ) => Message[];
  deleteMessage: (sessionId: SessionId, messageId: MessageId) => Promise<void>;
  triggerUserMessageSubmitted: (message: Message, source: UserMessageSubmittedSourceInput) => Promise<void>;
  onSessionSaved?: (result: SaveSessionResult) => void;
  onInvalidCanonicalResponse?: () => void;
}
