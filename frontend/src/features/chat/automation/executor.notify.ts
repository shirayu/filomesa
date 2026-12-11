import { createExecutionError } from "./executor.errors";
import {
  parseWorkflowNotificationLevel,
  WORKFLOW_NOTIFICATION_LEVEL,
  type WorkflowNotificationLevel,
} from "./notifyLevels";
import type { JsonObject, StepOutput } from "./types";

export interface NotifyUserDescriptor {
  level: WorkflowNotificationLevel;
  message?: string;
  messageKey?: string;
}

export type StepOutputWithNotification<TResult extends JsonObject = JsonObject> = StepOutput<TResult> & {
  notification?: NotifyUserDescriptor;
};

export const executeNotifyUserStep = (params: JsonObject): StepOutputWithNotification<JsonObject> => {
  const level = parseWorkflowNotificationLevel(params.level);
  if (level === null) {
    throw createExecutionError("step.notify.user 'level' must be one of: info, warning, error", {
      field: "level",
      value: params.level,
    });
  }

  const messageTemplate = params.message_template;
  if (typeof messageTemplate !== "string" || messageTemplate.trim().length === 0) {
    throw createExecutionError("step.notify.user requires non-empty 'message_template'", {
      field: "message_template",
    });
  }

  return {
    patch: {},
    result: { displayed: true },
    control: "continue",
    notification: {
      level,
      message: messageTemplate,
    },
  };
};

export const createWorkflowStoppedAfterStepFailedNotification = (): NotifyUserDescriptor => ({
  level: WORKFLOW_NOTIFICATION_LEVEL.WARNING,
  messageKey: "chat.workflow.stoppedAfterStepFailed",
});
