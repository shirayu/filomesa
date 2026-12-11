import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";

export const SEMANTIC_COLORS = {
  PRIMARY: "blue-600",
  PRIMARY_HOVER: "blue-700",
  PRIMARY_RING: "ring-blue-500",
  SUCCESS: "green-600",
  DANGER: "red-600",
  TEXT_PRIMARY: "text-gray-600",
  TEXT_MUTED: "text-gray-500",
  TEXT_PLACEHOLDER: "text-gray-400",
  BACKGROUND_MUTED: "bg-gray-50",
  BACKGROUND_LIGHT: "bg-gray-100",
  BACKGROUND_MEDIUM: "bg-gray-200",
  BORDER_DEFAULT: "border-border",
  HOVER_LIGHT: "hover:bg-gray-50",
  HOVER_MEDIUM: "hover:bg-gray-300",
  WHITE: "white",
} as const;

export const MARKDOWN_COPY_FEEDBACK_DURATION_MS = trustedDurationMilliseconds(2000);
export const ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS = trustedDurationMilliseconds(1200);
export const NOTIFICATION_TOAST_DURATION_MS = trustedDurationMilliseconds(10000);
export const AUTO_SAVE_DEBOUNCE_DELAY_MS = 600;
export const AUTO_SAVE_STATUS_RESET_DURATION_MS = trustedDurationMilliseconds(2000);
export const CHAT_MODEL_VIEW_SAVE_DEBOUNCE_MS = 250;
export const MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS = trustedDurationMilliseconds(500);
export const SECOND_TICK_INTERVAL_MS = 1000;
export const NORMAL_APP_READINESS_MAX_ATTEMPTS = 20;
export const NORMAL_APP_READINESS_POLL_INTERVAL_MS = 250;
export const MAX_VISIBLE_TOASTS = 6;
