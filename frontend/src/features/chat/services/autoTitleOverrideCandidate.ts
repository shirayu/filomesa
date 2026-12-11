import { buildBeforeStreamStartTriggerEvent } from "@/features/chat/automation/events";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import type { WireModelId } from "@/types/semantic-types.gen";
import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  BEFORE_STREAM_START_REQUEST_SOURCE_MODE,
  WORKFLOW_STEP_TYPE,
} from "@/types/workflow/contracts.gen";
import { selectEventsForTriggerImpl } from "../automation/evaluator.selection";
import { normalizeTitleRequest } from "./titleGenerationRequest";

const TITLE_GENERATION_MAX_COMPLETION_TOKENS = 512;

export const hasAutoTitleOverrideCandidate = ({
  messages,
  prompt,
  automationWorkflows,
  titleGenerationMediaEnabled,
  modelCapabilities,
  conversationModel,
  contextMaxChars,
}: {
  messages: Message[];
  prompt: string;
  automationWorkflows?: readonly WorkflowDefinition[];
  titleGenerationMediaEnabled: boolean;
  modelCapabilities?: ModelCapabilities;
  contextMaxChars: number;
  conversationModel: WireModelId | null;
}): boolean => {
  if (!automationWorkflows?.length || conversationModel === null) return false;
  const normalized = normalizeTitleRequest(
    messages,
    prompt,
    USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_title_generation_prompt,
    titleGenerationMediaEnabled,
    modelCapabilities,
    contextMaxChars,
  );
  const event = buildBeforeStreamStartTriggerEvent({
    selectedModel: null,
    conversationModel,
    chatParams: { max_completion_tokens: TITLE_GENERATION_MAX_COMPLETION_TOKENS, reasoning_effort: "none" },
    chatPromptConfig: null,
    requestMessages: normalized.requestMessages,
    assistantMessageId: createTemporaryMessageId(),
    requestSource: {
      kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CONVERSATION_TITLE_GENERATE,
      messageId: null,
      mode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
    },
  });
  const selected = selectEventsForTriggerImpl({
    workflows: automationWorkflows,
    trigger: event.trigger,
    context: { event: event.event, vars: {}, step_result: null },
  });
  return selected.some(({ event: workflowEvent }) =>
    workflowEvent.steps.some((step) => step.type === WORKFLOW_STEP_TYPE.SET_TITLE_OVERRIDE),
  );
};
