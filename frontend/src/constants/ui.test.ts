import { describe, expect, it } from "vitest";
import {
  ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS,
  AUTO_SAVE_DEBOUNCE_DELAY_MS,
  AUTO_SAVE_STATUS_RESET_DURATION_MS,
  CHAT_MODEL_VIEW_SAVE_DEBOUNCE_MS,
  MARKDOWN_COPY_FEEDBACK_DURATION_MS,
  MAX_VISIBLE_TOASTS,
  MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS,
  NORMAL_APP_READINESS_MAX_ATTEMPTS,
  NORMAL_APP_READINESS_POLL_INTERVAL_MS,
  NOTIFICATION_TOAST_DURATION_MS,
  SECOND_TICK_INTERVAL_MS,
} from "./ui";

describe("frontend UI timing contracts", () => {
  it("preserves existing feedback, debounce, polling, and tick durations", () => {
    expect({
      markdownCopy: MARKDOWN_COPY_FEEDBACK_DURATION_MS,
      activityLogCopy: ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS,
      notificationToast: NOTIFICATION_TOAST_DURATION_MS,
      autoSaveDebounce: AUTO_SAVE_DEBOUNCE_DELAY_MS,
      autoSaveStatusReset: AUTO_SAVE_STATUS_RESET_DURATION_MS,
      modelViewSaveDebounce: CHAT_MODEL_VIEW_SAVE_DEBOUNCE_MS,
      modelSelectorLongPress: MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS,
      readinessAttempts: NORMAL_APP_READINESS_MAX_ATTEMPTS,
      readinessInterval: NORMAL_APP_READINESS_POLL_INTERVAL_MS,
      secondTick: SECOND_TICK_INTERVAL_MS,
      maxVisibleToasts: MAX_VISIBLE_TOASTS,
    }).toEqual({
      markdownCopy: 2000,
      activityLogCopy: 1200,
      notificationToast: 10000,
      autoSaveDebounce: 600,
      autoSaveStatusReset: 2000,
      modelViewSaveDebounce: 250,
      modelSelectorLongPress: 500,
      readinessAttempts: 20,
      readinessInterval: 250,
      secondTick: 1000,
      maxVisibleToasts: 6,
    });
  });
});
