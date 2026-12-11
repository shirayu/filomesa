import { describe, expect, it } from "vitest";
import type { NotificationHistoryItem } from "@/types/notifications";
import { toNotificationDetailViewModel } from "./notificationDetailViewModel";

const fixtures: ReadonlyArray<{
  level: NotificationHistoryItem["level"];
  item: NotificationHistoryItem;
  expected: ReturnType<typeof toNotificationDetailViewModel>;
}> = [
  {
    level: "success",
    item: {
      id: "success",
      kind: "user-message",
      level: "success",
      source: "settings",
      message: "Saved successfully",
      details: { detail: "The settings were saved." },
      createdAt: 1,
      read: false,
    },
    expected: {
      message: "Saved successfully",
      detail: "The settings were saved.",
    },
  },
  {
    level: "info",
    item: {
      id: "info",
      kind: "user-message",
      level: "info",
      source: "system",
      message: "A new version is available",
      details: { context: { version: "2.0" } },
      createdAt: 2,
      read: false,
    },
    expected: {
      message: "A new version is available",
      context: { version: "2.0" },
    },
  },
  {
    level: "warning",
    item: {
      id: "warning",
      kind: "background-degradation",
      level: "warning",
      source: "settings",
      message: "Settings are using defaults",
      details: { detail: "The setting service could not be reached.", context: { retryInSeconds: 30 } },
      createdAt: 3,
      read: false,
    },
    expected: {
      message: "Settings are using defaults",
      detail: "The setting service could not be reached.",
      context: { retryInSeconds: 30 },
    },
  },
  {
    level: "error",
    item: {
      id: "error",
      kind: "operation-failure",
      level: "error",
      source: "api",
      message: "Could not load the conversation",
      details: { detail: "The conversation was not found.", context: { status: 404 } },
      error: { code: "error.chat.sessionNotFound", reason: "Conversation not found", retryable: false },
      createdAt: 4,
      read: false,
    },
    expected: {
      message: "Could not load the conversation",
      code: "error.chat.sessionNotFound",
      reason: "Conversation not found",
      detail: "The conversation was not found.",
      context: { status: 404 },
      retryable: false,
    },
  },
];

describe("toNotificationDetailViewModel", () => {
  it.each(fixtures)("maps the $level notification to the shared detail model", ({ item, expected }) => {
    expect(toNotificationDetailViewModel(item)).toEqual(expected);
  });

  it("omits empty optional rows while preserving false retryable values", () => {
    const item = fixtures[3].item;
    expect(
      toNotificationDetailViewModel({
        ...item,
        details: { detail: "", context: {} },
        error: { code: "error.chat.sessionNotFound", reason: "", retryable: false },
      }),
    ).toEqual({
      message: item.message,
      code: "error.chat.sessionNotFound",
      retryable: false,
    });
  });
});
