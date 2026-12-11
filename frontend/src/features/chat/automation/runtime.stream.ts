import { isPersistedMessageRole } from "@/features/chat/messages/editing";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";
import type { ChatPromptConfig, ProviderRequestOptions } from "@/types/api/types.gen";
import {
  zAssistantProviderRequestPatchMessage,
  zChatParams,
  zChatPromptConfig,
  zProviderRequestOptions,
  zUserProviderRequestPatchMessage,
} from "@/types/api/zod.gen";
import type { ChatParams, Message } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientDetailedError, formatZodIssuesForSafeDetail } from "@/types/errors";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { selectEventsForTriggerImpl } from "./evaluator.selection";
import type { NotifyUserDescriptor } from "./executor.notify";
import { assertJsonObject, isJsonObject } from "./executor.shared";
import type { AutomationGuardStore } from "./guards";
import { WorkflowFailError } from "./runtime.errors";
import {
  createInitialStepInput,
  createWorkflowExecutionStores,
  executeWorkflowEvent,
  type RequestMessagesMode,
  type RequestMessagesMutationStartIndex,
} from "./runtime.execution";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import type { BeforeStreamStartTriggerEvent, JsonObject, JsonValue, WorkflowDefinition } from "./types";

export type { RequestMessagesMode } from "./runtime.execution";

const toJsonObjectOrEmpty = (value: JsonValue | null | undefined): JsonObject => (isJsonObject(value) ? value : {});

const providerRequestPatchMessageSchemaForRole = (role: MessageRole) => {
  if (role === MESSAGE_ROLE.USER) return zUserProviderRequestPatchMessage;
  if (role === MESSAGE_ROLE.ASSISTANT) return zAssistantProviderRequestPatchMessage;
  return null;
};

/**
 * Converts workflow-mutated request.messages into typed messages for the provider
 * request. Any invalid entry must fail the whole automation run instead of being
 * dropped: silently shortening the message list here would send a syntactically
 * successful but semantically truncated request to the provider.
 */
const toRequestMessages = (
  value: JsonValue | null | undefined,
  requestMessagesMode: RequestMessagesMode,
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex,
): Message[] => {
  if (requestMessagesMutationStartIndex === null) return [];
  if (!Array.isArray(value)) {
    throw new Error("automation request messages must be an array");
  }
  if (requestMessagesMode === "replace" && value.length === 0) {
    throw new Error("automation replace request messages must not be empty");
  }
  if (
    !Number.isInteger(requestMessagesMutationStartIndex) ||
    requestMessagesMutationStartIndex < 0 ||
    requestMessagesMutationStartIndex > value.length
  ) {
    throw new Error("automation request message mutation boundary is invalid");
  }
  return value.slice(requestMessagesMutationStartIndex).map((entry, index) => {
    if (!isJsonObject(entry)) {
      throw new Error(`automation request message at index ${index} must be an object`);
    }
    const role = entry.role;
    const textContent = entry.text_content;
    if (!isPersistedMessageRole(role)) {
      throw new Error(`automation request message at index ${index} has an unsupported role`);
    }
    if (typeof textContent !== "string") {
      throw new Error(`automation request message at index ${index} is missing text_content`);
    }
    const schema = providerRequestPatchMessageSchemaForRole(role);
    if (!schema) {
      throw new Error(`automation request message at index ${index} has an unsupported role`);
    }
    if (!Array.isArray(entry.parts) || entry.parts.length === 0) {
      throw new Error(`automation request message at index ${index} must include non-empty parts`);
    }
    const parsedRequestMessage = schema.safeParse({ role, parts: entry.parts });
    if (!parsedRequestMessage.success) {
      throw new Error(
        `automation request message at index ${index} has invalid parts: ${parsedRequestMessage.error.message}`,
      );
    }
    return {
      id: createTemporaryMessageId(),
      role,
      parts: parsedRequestMessage.data.parts,
      text_content: textContent,
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      generation_request: null,
      generation_result: null,
      generation_telemetry: null,
    };
  });
};

export interface BeforeStreamStartAutomationInput {
  event: BeforeStreamStartTriggerEvent;
  workflows?: readonly WorkflowDefinition[];
  guardStore?: AutomationGuardStore;
}

export interface BeforeStreamStartAutomationResult {
  selectedWorkflowIds: WorkflowId[];
  debugTrace: DiagnosticStepTrace[];
  chatParams: ChatParams;
  chatPromptConfig: ChatPromptConfig | null;
  providerRequestOptions: ProviderRequestOptions | null;
  requestMessages: Message[];
  requestMessagesMode: RequestMessagesMode;
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
  titleOverride: string | null;
  notifications: NotifyUserDescriptor[];
}

export const applyBeforeStreamStartAutomation = async ({
  event,
  workflows = [],
  guardStore,
}: BeforeStreamStartAutomationInput): Promise<BeforeStreamStartAutomationResult> => {
  const context = {
    event: assertJsonObject(event.event, "event"),
    vars: {},
    step_result: null,
  };
  const selected = selectEventsForTriggerImpl({ workflows, trigger: event.trigger, context });

  let current = createInitialStepInput(event);
  const debugTrace: DiagnosticStepTrace[] = [];
  const notifications: NotifyUserDescriptor[] = [];
  const selectedWorkflowIds = [...new Set(selected.map((s) => s.workflow.id))];
  const stores = createWorkflowExecutionStores(guardStore);
  let requestMessagesMode: RequestMessagesMode = "unchanged";
  let requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex = null;
  for (const { workflow, event: workflowEvent } of selected) {
    try {
      const result = await executeWorkflowEvent(
        workflow,
        workflowEvent,
        current,
        debugTrace,
        stores,
        requestMessagesMode,
        requestMessagesMutationStartIndex,
      );
      current = result.nextInput;
      notifications.push(...result.notifications);
      requestMessagesMode = result.requestMessagesMode;
      requestMessagesMutationStartIndex = result.requestMessagesMutationStartIndex;
    } catch (error) {
      throw new WorkflowFailError(
        error instanceof Error ? error.message : "workflow failed",
        selectedWorkflowIds,
        debugTrace,
      );
    }
  }

  const chat = toJsonObjectOrEmpty(current.event.chat);
  const request = toJsonObjectOrEmpty(current.event.request);
  const nextChatParams = zChatParams.parse(toJsonObjectOrEmpty(chat.chat_params));
  const nextPromptConfig = isJsonObject(chat.chat_prompt_config)
    ? zChatPromptConfig.parse(chat.chat_prompt_config)
    : null;
  let providerRequestOptions: ProviderRequestOptions | null = null;
  if (isJsonObject(request.provider_request_options)) {
    const parsedOptions = zProviderRequestOptions.safeParse(request.provider_request_options);
    if (!parsedOptions.success) {
      throw new ClientDetailedError(
        CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        formatZodIssuesForSafeDetail(parsedOptions.error.issues),
      );
    }
    providerRequestOptions = parsedOptions.data;
  }

  let requestMessages: Message[];
  try {
    requestMessages = toRequestMessages(request.messages, requestMessagesMode, requestMessagesMutationStartIndex);
  } catch (error) {
    throw new WorkflowFailError(
      error instanceof Error ? error.message : "invalid automation request message",
      selectedWorkflowIds,
      debugTrace,
    );
  }

  return {
    selectedWorkflowIds,
    debugTrace,
    chatParams: nextChatParams,
    chatPromptConfig: nextPromptConfig,
    providerRequestOptions,
    requestMessages,
    requestMessagesMode,
    requestMessagesMutationStartIndex,
    titleOverride: typeof current.event.title_override === "string" ? current.event.title_override : null,
    notifications,
  };
};
