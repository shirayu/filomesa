import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { useNotificationActions } from "@/features/notifications/NotificationProvider";
import { NotificationSystemProvider } from "@/features/notifications/NotificationSystemProvider";
import { render, screen } from "@/test/utils/test-utils";
import { NotificationsPage } from "../notifications";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const SeedNotification = () => {
  const { notify } = useNotificationActions();
  return (
    <button
      type="button"
      onClick={() =>
        notify({
          kind: "user-message",
          level: "error",
          source: "system",
          message: "Notification page item",
        })
      }
    >
      seed-notification
    </button>
  );
};

/**
 * Regression coverage for the shared body UI contract: the fixed page and the
 * sidebar notification bell modal both render NotificationCenterContent, so
 * any change to that shared component shows up identically in both places
 * without a second body UI to maintain.
 */
describe("NotificationsPage", () => {
  it("renders the shared NotificationCenterContent with page-owned scrolling", async () => {
    const user = userEvent.setup();
    render(
      <NotificationSystemProvider>
        <SeedNotification />
        <NotificationsPage />
      </NotificationSystemProvider>,
    );

    await user.click(screen.getByRole("button", { name: "seed-notification" }));
    expect(screen.getByText("Notification page item")).toBeInTheDocument();
    expect(screen.getByTestId("notification-list")).not.toHaveClass("max-h-[60vh]");
  });
});
