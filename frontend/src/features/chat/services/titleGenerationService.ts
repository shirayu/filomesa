import { buildBeforeStreamStartTriggerEvent } from "@/features/chat/automation/events";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { apiClient } from "@/lib/api-client";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import type { ChatCompletionRequest, ModelCapabilities } from "@/types/api/types.gen";
import { zChatCompletionRequest } from "@/types/api/zod.gen";
import type { Message } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { WireModelId } from "@/types/semantic-types.gen";
import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  BEFORE_STREAM_START_REQUEST_SOURCE_MODE,
  type BeforeStreamStartRequestSourceMode,
  WORKFLOW_STEP_TYPE,
} from "@/types/workflow/contracts.gen";
import { selectEventsForTriggerImpl } from "../automation/evaluator.selection";
import { selectProviderContextMessages, toSessionlessChatCompletionMessage } from "../messages/providerRequestMessages";
import { resolveStreamPayload } from "./requestResolver";
import { normalizeTitleCandidate } from "./titleCandidate";
import { filterTitleRequestMessages, normalizeTitleRequest } from "./titleGenerationRequest";

const TITLE_GENERATION_CONFIG = {
  single: { maxCompletionTokens: 512 },
} as const;

const toCompletionMessages = (messages: Message[]): ChatCompletionRequest["messages"] =>
  selectProviderContextMessages(messages).map(toSessionlessChatCompletionMessage);

const isCompletionWithChoices = (value: object): value is object & { choices: unknown } => "choices" in value;

const requestTitleCompletion = async (requestBody: ChatCompletionRequest, signal?: AbortSignal): Promise<string> => {
  const response = await chatCompletionsApiChatCompletionsPost({ client: apiClient, body: requestBody, signal });
  // A completion that settles after Stop is discarded rather than applied.
  signal?.throwIfAborted();
  const completion = response.data;
  const completionObject = completion !== null && typeof completion === "object" ? completion : null;
  const hasCompletionObject = completionObject !== null;
  const hasChoicesField = hasCompletionObject && isCompletionWithChoices(completionObject);
  if (!completionObject || !hasChoicesField) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE, undefined, {
      hasCompletionObject,
      hasChoicesField,
    });
  }
  const choices = completionObject.choices as Array<{ message?: { content?: string } }>;
  const generatedContent = choices?.[0]?.message?.content;
  if (!generatedContent?.trim()) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, undefined, {
      hasGeneratedContent: false,
    });
  }
  return generatedContent;
};

const generateCompletion = async ({
  messages,
  prompt,
  defaultPrompt,
  model,
  maxCompletionTokens,
  sourceMode,
  assistantMessageId,
  automationWorkflows,
  titleGenerationMediaEnabled,
  modelCapabilities,
  conversationModel,
  contextMaxChars,
  runWithModelLease,
  signal,
}: {
  messages: Message[];
  prompt: string;
  defaultPrompt: string;
  model: WireModelId | null;
  maxCompletionTokens: number;
  sourceMode: BeforeStreamStartRequestSourceMode | null;
  assistantMessageId: ReturnType<typeof createTemporaryMessageId>;
  automationWorkflows?: readonly WorkflowDefinition[];
  titleGenerationMediaEnabled: boolean;
  contextMaxChars: number;
  modelCapabilities?: ModelCapabilities;
  conversationModel: WireModelId;
  runWithModelLease?: (model: WireModelId, operation: () => Promise<string | null>) => Promise<string | null>;
  signal?: AbortSignal;
}): Promise<string | null> => {
  signal?.throwIfAborted();
  const normalized = normalizeTitleRequest(
    messages,
    prompt,
    defaultPrompt,
    titleGenerationMediaEnabled,
    modelCapabilities,
    contextMaxChars,
  );
  // Use none as the title default; before-stream-start workflows can explicitly override it.
  const initialChatParams = { max_completion_tokens: maxCompletionTokens, reasoning_effort: "none" } as const;
  const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
    selectedModel: model,
    conversationModel,
    chatParams: initialChatParams,
    chatPromptConfig: null,
    requestMessages: normalized.requestMessages,
    assistantMessageId,
    requestSource: {
      kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CONVERSATION_TITLE_GENERATE,
      messageId: null,
      mode: sourceMode,
    },
  });
  const resolvePayload = () =>
    resolveStreamPayload(
      {
        chatParams: initialChatParams,
        chatPromptConfig: null,
        requestMessages: normalized.requestMessages,
        requestBuilder: {
          historyMessages: normalized.historyMessages,
          latestMessage: normalized.latestMessage,
        },
        automationWorkflows,
        modelCapabilities,
      },
      beforeStreamStartEvent,
    );
  const isAutoTitle = sourceMode === BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO;
  const selectedOverrideWorkflow =
    isAutoTitle &&
    selectEventsForTriggerImpl({
      workflows: automationWorkflows ?? [],
      trigger: beforeStreamStartEvent.trigger,
      context: { event: beforeStreamStartEvent.event, vars: {}, step_result: null },
    }).some(({ event: workflowEvent }) =>
      workflowEvent.steps.some((step) => step.type === WORKFLOW_STEP_TYPE.SET_TITLE_OVERRIDE),
    );
  const complete = async (resolved: Awaited<ReturnType<typeof resolvePayload>>): Promise<string | null> => {
    signal?.throwIfAborted();
    if (isAutoTitle && resolved.titleOverride !== null) return resolved.titleOverride;
    if (model === null) return null;
    const effectiveRequestMessages = filterTitleRequestMessages(
      resolved.effectiveRequestMessages,
      titleGenerationMediaEnabled,
      modelCapabilities,
    );
    if (effectiveRequestMessages.length === 0) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, {
        effectiveMessageCount: 0,
      });
    }
    const requestBody: ChatCompletionRequest = {
      ...resolved.effectiveChatParams,
      model,
      messages: toCompletionMessages(effectiveRequestMessages),
      stream: false,
    };
    zChatCompletionRequest.parse(requestBody);
    return requestTitleCompletion(requestBody, signal);
  };
  // The abort check runs inside the lease so that a Stop during model start or lease acquisition
  // sends no request and lets the lease runner release what it acquired.
  const withLease = (operation: () => Promise<string | null>): Promise<string | null> => {
    const guarded = () => {
      signal?.throwIfAborted();
      return operation();
    };
    return runWithModelLease && model ? runWithModelLease(model, guarded) : guarded();
  };
  if (selectedOverrideWorkflow) {
    const resolved = await resolvePayload();
    if (resolved.titleOverride !== null || model === null) return complete(resolved);
    return withLease(() => complete(resolved));
  }
  if (model === null) return null;
  return withLease(async () => complete(await resolvePayload()));
};

export const titleGenerationService = {
  generateTitle: async (
    messages: Message[],
    prompt: string,
    model: WireModelId | null,
    options: {
      conversationModel: WireModelId;
      contextMaxChars: number;
      automationWorkflows?: readonly WorkflowDefinition[];
      sourceMode?: BeforeStreamStartRequestSourceMode | null;
      titleGenerationMediaEnabled?: boolean;
      modelCapabilities?: ModelCapabilities;
      runWithModelLease?: (model: WireModelId, operation: () => Promise<string | null>) => Promise<string | null>;
      signal?: AbortSignal;
    },
  ): Promise<string | null> => {
    const generatedContent = await generateCompletion({
      messages,
      prompt,
      defaultPrompt: USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_title_generation_prompt,
      model,
      maxCompletionTokens: TITLE_GENERATION_CONFIG.single.maxCompletionTokens,
      sourceMode: options.sourceMode ?? null,
      assistantMessageId: createTemporaryMessageId(),
      automationWorkflows: options.automationWorkflows,
      titleGenerationMediaEnabled: options.titleGenerationMediaEnabled ?? false,
      modelCapabilities: options.modelCapabilities,
      conversationModel: options.conversationModel,
      contextMaxChars: options.contextMaxChars,
      runWithModelLease: options.runWithModelLease,
      signal: options.signal,
    });
    if (generatedContent === null) return null;
    const title = normalizeTitleCandidate(generatedContent);
    if (!title) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, undefined, {
        hasNormalizedTitle: false,
      });
    }
    return title;
  },

  generateMultipleTitles: async (
    messages: Message[],
    prompt: string,
    model: WireModelId,
    maxCompletionTokens: number,
    options: {
      conversationModel: WireModelId;
      contextMaxChars: number;
      automationWorkflows?: readonly WorkflowDefinition[];
      sourceMode?: BeforeStreamStartRequestSourceMode | null;
      titleGenerationMediaEnabled?: boolean;
      modelCapabilities?: ModelCapabilities;
      runWithModelLease?: (model: WireModelId, operation: () => Promise<string | null>) => Promise<string | null>;
      signal?: AbortSignal;
    },
  ): Promise<string[]> => {
    const generatedContent = await generateCompletion({
      messages,
      prompt,
      defaultPrompt: USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_multiple_title_generation_prompt,
      model,
      maxCompletionTokens,
      sourceMode: options.sourceMode ?? BEFORE_STREAM_START_REQUEST_SOURCE_MODE.MANUAL,
      assistantMessageId: createTemporaryMessageId(),
      automationWorkflows: options.automationWorkflows,
      titleGenerationMediaEnabled: options.titleGenerationMediaEnabled ?? false,
      modelCapabilities: options.modelCapabilities,
      conversationModel: options.conversationModel,
      contextMaxChars: options.contextMaxChars,
      signal: options.signal,
    });
    if (generatedContent === null) return [];
    const titles = generatedContent
      .split("\n")
      .map((line) => (line.endsWith("\r") ? line.slice(0, -1) : line))
      .map(normalizeTitleCandidate)
      .filter((title): title is string => title !== null);
    if (titles.length === 0) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_NO_VALID_CANDIDATES, undefined, {
        candidateCount: 0,
      });
    }
    return titles;
  },
};
