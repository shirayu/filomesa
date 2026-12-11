import { v4 as uuidv4 } from "uuid";
import { WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION, type WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { DiagnosticStepTrace } from "@/features/chat/automation/runtime";
import type { BeforeStreamStartTriggerEvent, StreamFinishedTriggerEvent } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { WorkflowId } from "@/types/semantic-types.gen";
import type { JsonObject, JsonValue } from "@/types/workflow/types.gen";

const toJsonValue = (value: unknown): JsonValue => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return value;
  }

  if (Array.isArray(value)) {
    return value.map((item) => toJsonValue(item));
  }

  if (typeof value === "object" && value !== null) {
    const result: JsonObject = {};
    for (const [key, item] of Object.entries(value)) {
      result[key] = toJsonValue(item);
    }
    return result;
  }

  return String(value);
};

export const toDebugJsonObject = (value: unknown): JsonObject => {
  const converted = toJsonValue(value);
  if (typeof converted === "object" && converted !== null && !Array.isArray(converted)) {
    return converted;
  }
  return {};
};

const getMessageTextContent = (message: Message): string => extractDisplayText(message);

const toDebugRequestMessages = (messages: Message[]): Array<{ role: Message["role"]; text_content: string }> => {
  return messages.map((message) => ({
    role: message.role,
    text_content: getMessageTextContent(message),
  }));
};

export const workflowFailErrorToOperationError = (err: { message: string }): OperationError => ({
  source: "workflow",
  message: err.message,
  retryable: false,
  cause: err,
});

export const buildWorkflowDebugEntry = ({
  trigger,
  event,
  selectedWorkflowIds,
  trace,
  beforeContext,
  afterContext,
}: {
  trigger: string;
  event: unknown;
  selectedWorkflowIds: WorkflowId[];
  trace: DiagnosticStepTrace[];
  beforeContext: unknown;
  afterContext: unknown;
}): WorkflowActivityLogEntry => ({
  kind: "workflow",
  id: uuidv4(),
  schema_version: WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION,
  timestamp: new Date().toISOString(),
  trigger,
  event: toDebugJsonObject(event),
  selectedWorkflowIds,
  trace,
  before: { context: toDebugJsonObject(beforeContext) },
  after: { context: toDebugJsonObject(afterContext) },
});

export const buildStreamFinishedDebugEntry = (
  event: StreamFinishedTriggerEvent,
  selectedWorkflowIds: WorkflowId[],
  trace: DiagnosticStepTrace[],
): WorkflowActivityLogEntry =>
  buildWorkflowDebugEntry({
    trigger: event.trigger,
    event: event.event,
    selectedWorkflowIds,
    trace,
    beforeContext: event.event,
    afterContext: event.event,
  });

export const buildBeforeStreamStartDebugEntry = (
  beforeStreamStartEvent: BeforeStreamStartTriggerEvent,
  selectedWorkflowIds: WorkflowId[],
  trace: DiagnosticStepTrace[],
  effectiveChatParams: unknown,
  effectiveChatPromptConfig: ChatPromptConfig | null,
  effectiveRequestMessages: Message[],
): WorkflowActivityLogEntry =>
  buildWorkflowDebugEntry({
    trigger: beforeStreamStartEvent.trigger,
    event: beforeStreamStartEvent.event,
    selectedWorkflowIds,
    trace,
    beforeContext: beforeStreamStartEvent.event,
    afterContext: {
      ...beforeStreamStartEvent.event,
      chat: {
        ...beforeStreamStartEvent.event.chat,
        chat_params: toDebugJsonObject(effectiveChatParams),
        chat_prompt_config: effectiveChatPromptConfig ? toDebugJsonObject(effectiveChatPromptConfig) : null,
      },
      request: {
        ...beforeStreamStartEvent.event.request,
        messages: toDebugRequestMessages(effectiveRequestMessages),
      },
    },
  });

export type { DiagnosticStepTrace, WorkflowActivityLogEntry };
