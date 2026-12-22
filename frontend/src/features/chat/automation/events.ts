import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { type FinishReason, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { MessageId, SessionId, WireModelId, WorkflowId, WorkflowInteractionId } from "@/types/semantic-types.gen";
import type {
  InteractionComponent,
  InteractionKind,
  SessionOpenedOpenReason,
  StreamFinishedStatus,
  WorkflowUiActionEventKind,
} from "@/types/workflow/contracts.gen";
import { WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { StreamStructuredOutputProjection } from "@/types/workflow/types.gen";
import type { BeforeStreamStartEventInput } from "./events.beforeStreamStart.types";
import { assertBeforeStreamStartModelAllowed } from "./events.beforeStreamStart.validation";
import {
  buildRequestMessagePayload,
  buildSubmittedMessageParts,
  type StreamFinishedTelemetryPayload,
  toJsonObject,
  toJsonValue,
} from "./events.payload";
import type {
  BeforeStreamStartChatPayload,
  BeforeStreamStartTriggerEvent,
  JsonValue,
  SessionOpenedTriggerEvent,
  StreamChatPayload,
  StreamChunkReceivedTriggerEvent,
  StreamFinishedTriggerEvent,
  UserMessageSubmittedSourceKind,
  UserMessageSubmittedTriggerEvent,
  WorkflowUiActionPayload,
  WorkflowUiActionTriggerEvent,
} from "./types";

export type { BeforeStreamStartEventInput, BeforeStreamStartRequestSource } from "./events.beforeStreamStart.types";

const BEFORE_STREAM_START_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START;
const USER_MESSAGE_SUBMITTED_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED;
const STREAM_CHUNK_RECEIVED_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED;
const STREAM_FINISHED_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED;
const SESSION_OPENED_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED;
const WORKFLOW_UI_ACTION_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION;

export interface StreamChatContextInput {
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  assistantMessageId: MessageId;
  regeneratingSourceMessageId?: MessageId | null;
  continuationSourceMessageId?: MessageId | null;
}

export interface UserMessageSubmittedSourceInput {
  kind: UserMessageSubmittedSourceKind;
  messageId?: MessageId | null;
}

export interface UserMessageSubmittedEventInput {
  sessionId: SessionId | null;
  isTempSession: boolean;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  source: UserMessageSubmittedSourceInput;
  message: Message;
}

export interface StreamChunkEventInput extends StreamChatContextInput {
  sequence: number;
  contentDelta?: string | null;
  reasoningDelta?: string | null;
  accumulatedContent: string;
  accumulatedReasoning: string;
  finishReason?: FinishReason | null;
  structuredOutput?: StreamStructuredOutputProjection | null;
}

export interface StreamFinishedEventInput extends StreamChatContextInput {
  status: StreamFinishedStatus;
  accumulatedContent: string;
  accumulatedReasoning: string;
  finishReason?: FinishReason | null;
  errorMessage?: string | null;
  requestMessages?: Message[];
  message: {
    id: MessageId;
    role: "assistant";
    text_content: string;
    parts: Array<Record<string, unknown>>;
  } | null;
  telemetry?: StreamFinishedTelemetryPayload | null;
}

export interface SessionOpenedEventInput {
  session_id: SessionId | null;
  is_temp_session: boolean;
  open_reason: SessionOpenedOpenReason;
}

export interface WorkflowUiActionEventInput {
  workflow_id: WorkflowId;
  interaction_id: WorkflowInteractionId;
  interaction_kind: InteractionKind;
  component: InteractionComponent;
  event_kind: WorkflowUiActionEventKind;
  value?: string | null;
  values?: unknown[] | null;
  payload_data?: WorkflowUiActionPayload | null;
  clear_on_action?: boolean;
  session_id: SessionId | null;
  message_id?: MessageId | null;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  requestMessages?: Message[];
}

export interface ChatBaseContextInput {
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
}

const requireNonNull = <T>(value: T | null, fieldName: string): T => {
  if (value === null) {
    throw new Error(`chat automation event requires ${fieldName}`);
  }
  return value;
};

const buildChatBaseContext = (
  input: ChatBaseContextInput,
  allowMissingModel = false,
): Omit<BeforeStreamStartChatPayload, "conversation_model"> => ({
  selected_model: allowMissingModel ? input.selectedModel : requireNonNull(input.selectedModel, "selectedModel"),
  chat_params: toJsonObject(input.chatParams),
  chat_prompt_config: input.chatPromptConfig ? toJsonObject(input.chatPromptConfig) : null,
});

const buildStreamChatContext = (input: StreamChatContextInput): StreamChatPayload => ({
  selected_model: requireNonNull(input.selectedModel, "selectedModel"),
  chat_params: toJsonObject(input.chatParams),
  chat_prompt_config: input.chatPromptConfig ? toJsonObject(input.chatPromptConfig) : null,
  assistant_message_id: input.assistantMessageId,
  regenerating_source_message_id: input.regeneratingSourceMessageId ?? null,
  continuation_source_message_id: input.continuationSourceMessageId ?? null,
});

export const buildBeforeStreamStartTriggerEvent = (
  input: BeforeStreamStartEventInput,
): BeforeStreamStartTriggerEvent => {
  assertBeforeStreamStartModelAllowed(input);
  return {
    trigger: BEFORE_STREAM_START_TRIGGER,
    event: {
      chat: {
        ...buildChatBaseContext(input, input.selectedModel === null),
        conversation_model: input.conversationModel,
      },
      request: {
        messages: input.requestMessages.map(buildRequestMessagePayload),
        assistant_message_id: input.assistantMessageId,
        regenerating_source_message_id: input.regeneratingSourceMessageId ?? null,
        continuation_source_message_id: input.continuationSourceMessageId ?? null,
        has_initial_content: (input.initialContent ?? "").length > 0,
        source: {
          kind: input.requestSource.kind,
          message_id: input.requestSource.messageId ?? null,
          mode: input.requestSource.mode ?? null,
        },
      },
    },
  };
};

export const buildUserMessageSubmittedTriggerEvent = (
  input: UserMessageSubmittedEventInput,
): UserMessageSubmittedTriggerEvent => {
  return {
    trigger: USER_MESSAGE_SUBMITTED_TRIGGER,
    event: {
      chat: {
        session_id: input.sessionId,
        is_temp_session: input.isTempSession,
        selected_model: requireNonNull(input.selectedModel, "selectedModel"),
        chat_params: toJsonObject(input.chatParams),
        chat_prompt_config: input.chatPromptConfig ? toJsonObject(input.chatPromptConfig) : null,
        source: {
          kind: input.source.kind,
          message_id: input.source.messageId ?? null,
        },
      },
      message: {
        id: requireNonNull(input.message.id, "message.id"),
        role: MESSAGE_ROLE.USER,
        text_content: extractDisplayText(input.message),
        parts: buildSubmittedMessageParts(input.message),
        parent_chat_message_id: input.message.parent_chat_message_id ?? null,
      },
    },
  };
};

export const buildStreamChunkReceivedTriggerEvent = (input: StreamChunkEventInput): StreamChunkReceivedTriggerEvent => {
  return {
    trigger: STREAM_CHUNK_RECEIVED_TRIGGER,
    event: {
      chat: buildStreamChatContext(input),
      stream: {
        sequence: input.sequence,
        content_delta: input.contentDelta ?? null,
        reasoning_delta: input.reasoningDelta ?? null,
        content: input.accumulatedContent,
        reasoning: input.accumulatedReasoning,
        finish_reason: input.finishReason ?? null,
        structured_output: input.structuredOutput ?? null,
      },
    },
  };
};

export const buildStreamFinishedTriggerEvent = (input: StreamFinishedEventInput): StreamFinishedTriggerEvent => {
  return {
    trigger: STREAM_FINISHED_TRIGGER,
    event: {
      chat: buildStreamChatContext(input),
      stream: {
        status: input.status,
        content: input.accumulatedContent,
        reasoning: input.accumulatedReasoning,
        finish_reason: input.finishReason ?? null,
        error_message: input.errorMessage ?? null,
      },
      request: {
        messages: (input.requestMessages ?? []).map(buildRequestMessagePayload),
      },
      message: input.message === null ? null : toJsonObject(input.message),
      telemetry:
        input.telemetry !== undefined ? (input.telemetry === null ? null : toJsonObject(input.telemetry)) : null,
    },
  };
};

export const buildSessionOpenedEvent = (input: SessionOpenedEventInput): SessionOpenedTriggerEvent => {
  return {
    trigger: SESSION_OPENED_TRIGGER,
    event: {
      chat: {
        session_id: input.session_id,
        is_temp_session: input.is_temp_session,
        open_reason: input.open_reason,
      },
    },
  };
};

export const buildWorkflowUiActionEvent = (input: WorkflowUiActionEventInput): WorkflowUiActionTriggerEvent => {
  return {
    trigger: WORKFLOW_UI_ACTION_TRIGGER,
    event: {
      interaction: {
        workflow_id: input.workflow_id,
        interaction_id: input.interaction_id,
        interaction_kind: input.interaction_kind,
        component: input.component,
        event_kind: input.event_kind,
        value: input.value ?? null,
        values:
          input.values?.map((item) => toJsonValue(item)).filter((item): item is JsonValue => item !== undefined) ??
          null,
        payload: input.payload_data ? { action: input.payload_data.action } : null,
      },
      chat: {
        ...buildChatBaseContext(input),
        session_id: input.session_id,
        message_id: input.message_id ?? null,
      },
      request: {
        messages: (input.requestMessages ?? []).map(buildRequestMessagePayload),
      },
    },
  };
};
