import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { NotificationBell } from "./NotificationBell";
import { useNotificationActions } from "./NotificationProvider";
import { NotificationSystemProvider } from "./NotificationSystemProvider";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const Seed = () => {
  const { notify } = useNotificationActions();
  return (
    <button
      type="button"
      onClick={() => notify({ kind: "user-message", level: "error", source: "api", message: "failed" })}
    >
      seed
    </button>
  );
};

/**
 * Intentionally not wrapped in a Router: App.tsx mounts NotificationSystemProvider outside
 * of <Router>, so this harness matches production and catches router-dependent components
 * (e.g. react-router's Link) accidentally being used inside the notification center.
 */
const Harness = () => (
  <NotificationSystemProvider>
    <Seed />
    <NotificationBell />
  </NotificationSystemProvider>
);

describe("NotificationBell", () => {
  it("shows no unread badge when history is empty", () => {
    render(<Harness />);
    expect(screen.queryByText(/^\d+$/)).not.toBeInTheDocument();
  });

  it("shows an unread count badge after a notification arrives and opens the center on click", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed"));

    expect(screen.getByText("1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /unread notification/ }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});
