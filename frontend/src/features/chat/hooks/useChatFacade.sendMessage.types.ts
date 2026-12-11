import type {
  BeforeStreamStartRequestSource,
  UserMessageSubmittedSourceInput,
} from "@/features/chat/automation/events";
import type { SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import type { MessageRole } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { Message, RenderableAttachmentPart } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";
import type { StreamFinalState } from "./useChatStreaming.automation";

export interface SendMessageWithAutomationInput {
  inputValue: string;
  attachmentParts?: RenderableAttachmentPart[];
  role: MessageRole;
  shouldGenerateResponse?: boolean;
  isLoading: boolean;
  sessionId: SessionId | undefined;
  messages: Message[];
  chatPromptConfig?: ChatPromptConfig | null;
  hasUserMessageSubmittedAutomation: boolean;
  addMessage: (message: Message) => void;
  triggerUserMessageSubmitted: (
    message: Message,
    source: UserMessageSubmittedSourceInput,
    signal?: AbortSignal,
  ) => Promise<void>;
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
    continuationOptions?: { editedContent?: string | null; deleteSourceAfterContinue?: boolean },
    abortPolicy?: "commit-partial" | "discard-partial",
  ) => Promise<StreamFinalState | null>;
  onGenerationPendingChange?: (pending: boolean) => void;
  preparationSignal?: AbortSignal;
  isPreparationCurrent?: () => boolean;
  onGenerationHandoff?: () => void;
  removeMessage?: (messageId: MessageId) => void;
  onPreparationCanceled?: (reason: "canceled" | "failed") => void | Promise<void>;
  onLatePreparationSettled?: () => void | Promise<void>;
  buildRequestMessages: (
    historyMessages: Message[],
    currentMessage: Message,
    promptConfig: ChatPromptConfig | null | undefined,
  ) => Message[];
  onAdmitted?: () => void;
  isTempMode?: boolean;
  saveOnlyMessage?: (messages: Message[]) => Promise<SaveSessionResult>;
  applyCanonicalMessage?: (
    optimisticId: MessageId,
    message: NonNullable<SaveSessionResult>["saved_messages"][number],
  ) => void;
  onSessionSaved?: (result: SaveSessionResult) => void;
}

export type SendMessageResult =
  | ({ admission: "admitted" } & PersistedMessageActionResult)
  | {
      admission: "admitted";
      status: "aborted";
      reason: "preparation-canceled";
    }
  | {
      admission: "blocked-before-admission";
      reason: "session-mutation-gate" | "invalid-message";
    }
  | {
      admission: "not-requested";
      reason: "empty-input" | "busy";
      status: "noop";
    };

export type SendMessageOptions = Pick<
  SendMessageWithAutomationInput,
  "shouldGenerateResponse" | "attachmentParts" | "onAdmitted" | "onPreparationCanceled"
>;
