import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";

export const NOOP_NOTIFY_REASON = {
  BUSY: "busy",
  REGENERATE_TARGET_NOT_ASSISTANT: "regenerate-target-not-assistant",
  REGENERATE_NO_PARENT: "regenerate-no-parent",
  REGENERATE_PARENT_NOT_USER: "regenerate-parent-not-user",
  REGENERATE_EMPTY_BRANCH: "regenerate-empty-branch",
  CONTINUE_PREPARE_FAILED: "continue-prepare-failed",
} as const;

export type NoopNotifyReason = (typeof NOOP_NOTIFY_REASON)[keyof typeof NOOP_NOTIFY_REASON];

export const createNonNotifyingNoopResult = (): PersistedMessageActionResult => ({
  status: "noop",
  notify: false,
});

export const createNotifyingNoopResult = (reason: NoopNotifyReason): PersistedMessageActionResult => ({
  status: "noop",
  notify: true,
  reason,
});
