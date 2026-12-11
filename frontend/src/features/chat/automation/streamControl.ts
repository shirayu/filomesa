import type { MessageId, WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import { createExecutionError } from "./executor.errors";
import { isJsonObject } from "./executor.shared";
import type { JsonObject, StepInput } from "./types";

export interface AutomationStreamController {
  pause: () => void;
  resume: () => void;
  isPaused: () => boolean;
}

export interface AutomationStreamControlStore {
  register: (assistantMessageId: MessageId | string, controller: AutomationStreamController | null) => void;
  require: (assistantMessageId: MessageId | string) => AutomationStreamController;
  markResumeBlocked: (workflowId: WorkflowId, runId: WorkflowRunId) => void;
  isResumeBlocked: (workflowId: WorkflowId, runId: WorkflowRunId) => boolean;
  clearResumeBlocked: (workflowId: WorkflowId, runId: WorkflowRunId) => void;
  reset: () => void;
}

export const createAutomationStreamControlStore = (): AutomationStreamControlStore => {
  const resumeBlockedRuns = new Set<string>();
  const activeStreamControllers = new Map<string, AutomationStreamController>();
  const toRunKey = (workflowId: WorkflowId, runId: WorkflowRunId): string => `${workflowId}:${runId}`;
  return {
    register(assistantMessageId, controller) {
      if (controller) {
        activeStreamControllers.set(assistantMessageId, controller);
      } else {
        activeStreamControllers.delete(assistantMessageId);
      }
    },
    require(assistantMessageId) {
      const controller = activeStreamControllers.get(assistantMessageId);
      if (!controller) {
        throw createExecutionError("stream control is not available for automation step", {
          module: "chat.automation.streamControl",
        });
      }
      return controller;
    },
    markResumeBlocked(workflowId, runId) {
      resumeBlockedRuns.add(toRunKey(workflowId, runId));
    },
    isResumeBlocked(workflowId, runId) {
      return resumeBlockedRuns.has(toRunKey(workflowId, runId));
    },
    clearResumeBlocked(workflowId, runId) {
      resumeBlockedRuns.delete(toRunKey(workflowId, runId));
    },
    reset() {
      activeStreamControllers.clear();
      resumeBlockedRuns.clear();
    },
  };
};

const getObjectProperty = (value: unknown, key: string): unknown => {
  if (!isJsonObject(value)) {
    return undefined;
  }
  return value[key];
};

const resolveAssistantMessageId = (event: JsonObject): MessageId | string | null => {
  // lint: primitive-type-exempt - client-side UI identifier
  const requestAssistantMessageId = getObjectProperty(getObjectProperty(event, "request"), "assistant_message_id");
  if (typeof requestAssistantMessageId === "string" && requestAssistantMessageId.length > 0) {
    return requestAssistantMessageId;
  }

  // lint: primitive-type-exempt - client-side UI identifier
  const chatAssistantMessageId = getObjectProperty(getObjectProperty(event, "chat"), "assistant_message_id");
  if (typeof chatAssistantMessageId === "string" && chatAssistantMessageId.length > 0) {
    return chatAssistantMessageId;
  }

  return null;
};

export const resolveAutomationStreamControllerScope = (input: StepInput): MessageId | string => {
  const assistantMessageId = resolveAssistantMessageId(input.event);
  if (assistantMessageId) {
    return assistantMessageId;
  }

  throw createExecutionError("stream control is not available for automation step", {
    module: "chat.automation.streamControl",
  });
};
