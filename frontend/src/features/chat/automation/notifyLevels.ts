import { NOTIFICATION_LEVEL, type NotificationLevel } from "@/types/notifications";

export const WORKFLOW_NOTIFICATION_LEVEL = {
  INFO: NOTIFICATION_LEVEL.INFO,
  WARNING: NOTIFICATION_LEVEL.WARNING,
  ERROR: NOTIFICATION_LEVEL.ERROR,
} as const;

export type WorkflowNotificationLevel = Exclude<NotificationLevel, typeof NOTIFICATION_LEVEL.SUCCESS>;

const WORKFLOW_NOTIFICATION_LEVELS = [
  WORKFLOW_NOTIFICATION_LEVEL.INFO,
  WORKFLOW_NOTIFICATION_LEVEL.WARNING,
  WORKFLOW_NOTIFICATION_LEVEL.ERROR,
] as const satisfies readonly WorkflowNotificationLevel[];

export const isWorkflowNotificationLevel = (value: unknown): value is WorkflowNotificationLevel =>
  typeof value === "string" && (WORKFLOW_NOTIFICATION_LEVELS as readonly string[]).includes(value);

export const parseWorkflowNotificationLevel = (value: unknown): WorkflowNotificationLevel | null =>
  isWorkflowNotificationLevel(value) ? value : null;
