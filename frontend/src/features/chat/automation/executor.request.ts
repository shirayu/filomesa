import { isPersistedMessageRole } from "@/features/chat/messages/editing";
import {
  MESSAGE_ROLE,
  type MessageRole,
  PROVIDER_REQUEST_PATCH_MODE,
  type ProviderRequestPatchMode,
} from "@/types/api/contracts.gen";
import { createExecutionError } from "./executor.errors";
import { deepMergeJsonObject, isJsonObject, toJsonObject } from "./executor.shared";
import type { JsonObject, JsonValue, StepInput, StepOutput } from "./types";

export interface RequestMessageLike {
  role: MessageRole;
  content: string;
  parts?: JsonObject[];
}

type ParsedRequestMessage = JsonObject & {
  role: MessageRole;
  text_content: string;
  parts: JsonObject[];
};

const parseRequestMessage = (value: JsonValue, field: string): ParsedRequestMessage => {
  if (!isJsonObject(value)) {
    throw createExecutionError(`${field} must contain objects`, { field });
  }
  const role = value.role;
  const textContent = value.text_content;
  if (!isPersistedMessageRole(role)) {
    throw createExecutionError(`${field} requires valid 'role'`, { field: `${field}.role` });
  }
  if (typeof textContent !== "string" || textContent.trim().length === 0) {
    throw createExecutionError(`${field} requires non-empty 'text_content'`, { field: `${field}.text_content` });
  }
  if (!Array.isArray(value.parts) || value.parts.length === 0) {
    throw createExecutionError(`${field} requires non-empty 'parts'`, { field: `${field}.parts` });
  }
  const parts = value.parts.map((part, index) => {
    if (!isJsonObject(part)) {
      throw createExecutionError(`${field}.parts[${index}] must be an object`, {
        field: `${field}.parts[${index}]`,
      });
    }
    return part;
  });
  return { ...value, role, text_content: textContent, parts };
};

export const extractRequestMessages = (input: StepInput): RequestMessageLike[] => {
  const request = isJsonObject(input.event.request) ? input.event.request : {};
  const messages = request.messages;
  if (!Array.isArray(messages)) {
    throw createExecutionError("event.request.messages must be an array", { field: "event.request.messages" });
  }
  return messages.map((message, index) => {
    const parsed = parseRequestMessage(message, `event.request.messages[${index}]`);
    return {
      role: parsed.role,
      content: parsed.text_content,
      parts: parsed.parts,
    };
  });
};

export const executeAppendRequestMessageStep = (params: JsonObject): StepOutput<JsonObject> => {
  const role = params.role;
  if (!isPersistedMessageRole(role)) {
    throw createExecutionError("step.append.request_message requires valid 'role'", {
      field: "role",
    });
  }
  if (role === MESSAGE_ROLE.SYSTEM) {
    throw createExecutionError(
      "step.append.request_message does not allow role='system'. " +
        "System messages must be at the beginning of the message list; " +
        "use step.set.chat_prompt_config with manual_prompt_template instead.",
      { field: "role" },
    );
  }

  const contentTemplate = params.content_template;
  if (typeof contentTemplate !== "string") {
    throw createExecutionError("step.append.request_message requires string 'content_template'", {
      field: "content_template",
    });
  }
  if (contentTemplate.trim().length === 0) {
    throw createExecutionError("step.append.request_message content_template must not be empty", {
      field: "content_template",
    });
  }

  const requestMessage: JsonObject = {
    role,
    text_content: contentTemplate,
    parts: [{ type: "text", text: contentTemplate }],
  };

  return {
    patch: {
      request_messages: [requestMessage],
    },
    result: requestMessage,
    control: "continue",
  };
};

export const executeSetRequestContextStep = (params: JsonObject, input: StepInput): StepOutput<JsonObject> => {
  const patch: StepOutput<JsonObject>["patch"] = {};
  const result: JsonObject = {};
  let requestMessagesMode: ProviderRequestPatchMode | undefined;

  if (Object.hasOwn(params, "request_messages")) {
    const requestMessages = params.request_messages;
    if (!Array.isArray(requestMessages)) {
      throw createExecutionError("step.set.request_context request_messages must be an array", {
        field: "request_messages",
      });
    }
    if (requestMessages.length === 0) {
      throw createExecutionError("step.set.request_context request_messages must not be empty", {
        field: "request_messages",
      });
    }
    const normalizedMessages = requestMessages.map((message) => parseRequestMessage(message, "request_messages"));
    patch.request_messages = normalizedMessages;
    result.request_messages = normalizedMessages;
    requestMessagesMode = PROVIDER_REQUEST_PATCH_MODE.REPLACE;
  }

  if (Object.hasOwn(params, "chat_params")) {
    const chatParamsPatch = toJsonObject(params.chat_params, "chat_params");
    patch.chat_params = chatParamsPatch;
    const currentChatParams =
      isJsonObject(input.event.chat) && isJsonObject(input.event.chat.chat_params) ? input.event.chat.chat_params : {};
    result.chat_params = deepMergeJsonObject(currentChatParams, chatParamsPatch);
  }

  if (Object.hasOwn(params, "chat_prompt_config")) {
    const chatPromptConfigPatch = toJsonObject(params.chat_prompt_config, "chat_prompt_config");
    patch.chat_prompt_config = chatPromptConfigPatch;
    const currentChatPromptConfig =
      isJsonObject(input.event.chat) && isJsonObject(input.event.chat.chat_prompt_config)
        ? input.event.chat.chat_prompt_config
        : {};
    result.chat_prompt_config = deepMergeJsonObject(currentChatPromptConfig, chatPromptConfigPatch);
  }

  return {
    patch,
    result,
    control: "continue",
    ...(requestMessagesMode ? { internal: { request_messages_mode: requestMessagesMode } } : {}),
  };
};
