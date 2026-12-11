import { PROVIDER_REQUEST_PATCH_MODE } from "@/types/api/contracts.gen";
import { deepMergeJsonObject, isJsonObject } from "./executor.shared";
import type { JsonObject, StepInput, StepOutput } from "./types";

const isPatchObject = (value: JsonObject | null | undefined): value is JsonObject =>
  value !== null && value !== undefined && typeof value === "object" && !Array.isArray(value);

const mergeIntoEventChat = (event: JsonObject, output: StepOutput): JsonObject => {
  const eventChat = isJsonObject(event.chat) ? event.chat : {};
  const nextEventChat: JsonObject = { ...eventChat };

  if (isPatchObject(output.patch.chat_params)) {
    const currentChatParams = isJsonObject(eventChat.chat_params) ? eventChat.chat_params : {};
    nextEventChat.chat_params = deepMergeJsonObject(currentChatParams, output.patch.chat_params);
  }

  if (isPatchObject(output.patch.chat_prompt_config)) {
    const currentPromptConfig = isJsonObject(eventChat.chat_prompt_config) ? eventChat.chat_prompt_config : {};
    nextEventChat.chat_prompt_config = deepMergeJsonObject(currentPromptConfig, output.patch.chat_prompt_config);
  }

  return {
    ...event,
    chat: nextEventChat,
  };
};

const mergeIntoEventRequest = (event: JsonObject, output: StepOutput): JsonObject => {
  if (!output.patch.request_messages && !output.patch.provider_request_options) {
    return event;
  }

  const eventRequest = isJsonObject(event.request) ? event.request : {};
  const currentMessages = Array.isArray(eventRequest.messages) ? eventRequest.messages : [];
  const appendedMessages = output.patch.request_messages ?? [];
  const nextMessages =
    output.internal?.request_messages_mode === PROVIDER_REQUEST_PATCH_MODE.REPLACE
      ? appendedMessages
      : [...currentMessages, ...appendedMessages];
  const nextRequest = {
    ...eventRequest,
    ...(output.patch.request_messages ? { messages: nextMessages } : {}),
    ...(output.patch.provider_request_options
      ? { provider_request_options: output.patch.provider_request_options }
      : {}),
  };

  return {
    ...event,
    request: {
      ...nextRequest,
    },
  };
};

export const applyStepPatch = (current: StepInput, output: StepOutput): StepInput => {
  const nextEvent = mergeIntoEventRequest(mergeIntoEventChat(current.event, output), output);
  const nextVars = output.patch.vars ? deepMergeJsonObject(current.vars, output.patch.vars) : current.vars;
  const nextStepResult = isJsonObject(output.result) ? output.result : { value: output.result };

  return {
    ...current,
    event: {
      ...nextEvent,
      ...(output.patch.title_override !== undefined ? { title_override: output.patch.title_override } : {}),
    },
    vars: nextVars,
    step_result: nextStepResult,
  };
};
