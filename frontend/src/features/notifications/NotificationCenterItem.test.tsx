import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import type { NotificationHistoryItem } from "@/types/notifications";
import { parseActionId, parseErrorId, parseRequestCorrelationId, parseSessionId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { NotificationCenterItem } from "./NotificationCenterItem";

vi.mock("@/utils/clipboard", () => ({ copyToClipboard: vi.fn().mockResolvedValue(undefined) }));

const item = {
  id: "notification-1",
  kind: "operation-failure" as const,
  level: "error" as const,
  source: "chat" as const,
  message: "The operation failed.",
  error: {
    errorId: parseErrorId("11111111-1111-4111-8111-111111111111"),
    requestCorrelationId: parseRequestCorrelationId("22222222-2222-4222-8222-222222222222"),
    actionId: parseActionId("33333333-3333-4333-8333-333333333333"),
    sessionId: parseSessionId("44444444-4444-4444-8444-444444444444"),
    timestamp: "2026-09-03T00:00:00.000Z",
  },
  createdAt: 0,
  read: false,
};

describe("NotificationCenterItem tracking details", () => {
  it("shortens trace identifiers while copying their complete received values", async () => {
    const user = userEvent.setup();
    render(<NotificationCenterItem item={item} expanded onToggle={vi.fn()} onDismiss={vi.fn()} />);

    expect(screen.getByTestId("notification-tracking-value-errorId")).toHaveTextContent(
      "11111111-1111-4111-8111-111111111111",
    );
    expect(screen.getByTestId("notification-tracking-value-requestCorrelationId")).toHaveTextContent(
      "22222222…22222222",
    );
    expect(screen.getByTestId("notification-tracking-value-actionId")).toHaveTextContent("33333333…33333333");
    expect(screen.getByTestId("notification-tracking-value-sessionId")).toHaveTextContent("44444444…44444444");

    await user.click(screen.getByTestId("notification-tracking-copy-requestCorrelationId"));
    expect(copyToClipboard).toHaveBeenCalledWith("22222222-2222-4222-8222-222222222222");
    expect(screen.getByRole("button", { name: "Request ID copied" })).toBeInTheDocument();
  });

  it("shows validated provider detail, status, phase, and correlation in notification history", () => {
    const diagnosticItem: NotificationHistoryItem = {
      ...item,
      details: {
        detail: "model not found",
        context: {
          status_code: 404,
          error_type: "not_found_error",
          provider_code: "model_not_found",
          phase: "request",
          chunk_count: 0,
        },
      },
      error: {
        ...item.error,
        code: CHAT_ERROR_CODE.MODEL_UNAVAILABLE,
        reason: "The selected model is currently unavailable.",
      },
    };

    render(<NotificationCenterItem item={diagnosticItem} expanded onToggle={vi.fn()} onDismiss={vi.fn()} />);

    expect(screen.getByText("model not found")).toBeInTheDocument();
    expect(screen.getByText("The selected model is currently unavailable.")).toBeInTheDocument();
    expect(screen.getByText(/"status_code": 404/)).toBeInTheDocument();
    expect(screen.getByTestId("notification-tracking-value-requestCorrelationId")).toHaveTextContent(
      "22222222…22222222",
    );
  });

  it.each<NotificationHistoryItem["level"]>(["success", "info", "warning", "error"])(
    "uses the shared detail panel for %s notifications",
    (level) => {
      const levelItem: NotificationHistoryItem =
        level === "error"
          ? { ...item, level, details: { detail: "shared detail" }, error: { retryable: false } }
          : {
              id: `notification-${level}`,
              kind: "user-message",
              level,
              source: "settings",
              message: `${level} message`,
              details: { detail: "shared detail" },
              createdAt: 0,
              read: false,
            };

      render(<NotificationCenterItem item={levelItem} expanded onToggle={vi.fn()} onDismiss={vi.fn()} />);

      expect(screen.getByTestId("notification-detail-panel")).toBeInTheDocument();
      expect(screen.getAllByText(levelItem.message).length).toBeGreaterThan(0);
      expect(screen.getAllByText("shared detail").length).toBeGreaterThan(0);
    },
  );
});
