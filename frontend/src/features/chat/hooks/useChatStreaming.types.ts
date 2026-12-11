import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { BeforeStreamStartRequestSource } from "@/features/chat/automation/events";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { StreamDispatchResult } from "@/features/chat/automation/streamRuntime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "@/features/chat/automation/types";
import type { LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import type { PersistedMutationEvidenceByStep, PersistedMutationExecutionEvidence } from "@/types/api/contracts.gen";
import type {
  ChatPromptConfig,
  GenerationRequestSnapshot,
  GenerationResult,
  GenerationTelemetryOutput,
  ModelCapabilities,
  ModelLoadingStreamEvent,
  ProviderRequestOptions,
} from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { ActionId, MessageId, PartId, SessionId, SessionRevision, WireModelId } from "@/types/semantic-types.gen";
import type {
  PersistedChatMessageStreamPayload,
  PersistedStreamMessageMetadata,
  StreamControlFrame,
} from "../streaming/chatStream.chunks";
import type { MessageOperationState } from "./useChatMessageActionsTypes";

export interface StreamingGenerationData {
  generation_request?: GenerationRequestSnapshot | null;
  generation_result?: GenerationResult | null;
  generation_telemetry?: GenerationTelemetryOutput | null;
  persisted_chat_message?: PersistedChatMessageStreamPayload | null;
  persisted_message?: PersistedStreamMessageMetadata | null;
  persistence_evidence?: PersistedMutationExecutionEvidence | null;
  evidence_by_step?: PersistedMutationEvidenceByStep | null;
  session_revision?: SessionRevision | null;
  final_content?: string;
  final_reasoning?: string;
  /** Frontend-only evidence used to protect a failed partial from same-tab history replacement. */
  local_partial_failure?: { session_id: SessionId; action_id: ActionId };
}

export interface StreamingCallbacks {
  onContentUpdate: (messageId: MessageId, content: string) => void;
  onReasoningUpdate: (messageId: MessageId, reasoningText: string) => void;
  onModelLoading?: (event: ModelLoadingStreamEvent | null) => void;
  onInitializeStreamBuffer: (messageId: MessageId, answerPartId: PartId, initialContent: string) => void;
  onReasoningPartIdAssigned: (messageId: MessageId, reasoningPartId: PartId) => void;
  onFinish: (messageId: MessageId, data: StreamingGenerationData) => void;
  onError: (error: OperationError) => void;
  onRemoveMessage: (messageId: MessageId) => void;
  onPartialErrorFinalized?: (messageId: MessageId) => void;
  setIsLoading: (loading: boolean) => void;
  setStreamingMessageId: (id: MessageId | null) => void;
  setRegeneratingMessageId: (setter: ((current: MessageId | null) => MessageId | null) | MessageId | null) => void;
  setMessageOperationState: (
    setter: ((current: MessageOperationState) => MessageOperationState) | MessageOperationState,
  ) => void;
  onStreamFinished?: (result: StreamDispatchResult) => void;
  onControlFrame?: (frame: StreamControlFrame) => void;
  onLocalActionDefinitiveFailure?: () => void;
  recoverSessionRevision?: (sessionId: SessionId) => Promise<SessionRevision | null | undefined>;
  localStreamLifecycle?: LocalStreamLifecycle;
}

export interface StreamOptions {
  sessionId?: SessionId;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  providerRequestOptions?: ProviderRequestOptions | null;
  modelCapabilities?: ModelCapabilities;
  requestMessages: Message[];
  requestBuilder: {
    historyMessages: Message[];
    latestMessage: Message;
    providerOnlyTrailingMessages?: Message[];
  };
  assistantMessageId: MessageId;
  regeneratingSourceMessageId?: MessageId | null;
  initialContent?: string;
  continuationSourceMessageId?: MessageId | null;
  continuationEditedContent?: string | null;
  deleteSourceAfterContinue?: boolean;
  requestSource: BeforeStreamStartRequestSource;
  onBeforeStreamStartEvent?: (event: BeforeStreamStartTriggerEvent) => void;
  automationWorkflows?: readonly WorkflowDefinition[];
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  signal?: AbortSignal;
  abortPolicy?: "commit-partial" | "discard-partial";
}
