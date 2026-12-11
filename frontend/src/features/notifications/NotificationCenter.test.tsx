import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";
import { describe, expect, it, vi } from "vitest";
import { requireHtmlElement, requireSonnerAction } from "@/test/utils/typed-test-fixtures";
import { NotificationBell } from "./NotificationBell";
import { useNotificationCenter } from "./NotificationCenterProvider";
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

const OpenCenterButton = () => {
  const { openCenter } = useNotificationCenter();
  return (
    <button type="button" onClick={openCenter}>
      open-center
    </button>
  );
};

const Seed = () => {
  const { notify } = useNotificationActions();
  return (
    <button
      type="button"
      onClick={() =>
        notify({
          kind: "user-message",
          level: "error",
          source: "api",
          message: "Something failed",
          details: { detail: "detail text" },
          error: { code: "error.chat.sessionNotFound" },
        })
      }
    >
      seed
    </button>
  );
};

const SeedContextOnly = () => {
  const { notify } = useNotificationActions();
  return (
    <button
      type="button"
      onClick={() =>
        notify({
          kind: "user-message",
          level: "warning",
          source: "system",
          message: "Context-only warning",
          details: { detail: "plain detail", context: { requestId: "req-1" } },
        })
      }
    >
      seed-context-only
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
    <OpenCenterButton />
    <Seed />
    <SeedContextOnly />
    <NotificationBell />
  </NotificationSystemProvider>
);

describe("NotificationCenter", () => {
  it("does not mount modal content while closed", () => {
    render(<Harness />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows an empty state when there is no history", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("open-center"));

    expect(await screen.findByText("No notifications yet.")).toBeInTheDocument();
  });

  it("lists notifications, filters by multiple levels/sources, and clears all", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed"));
    await user.click(screen.getByText("seed-context-only"));
    await user.click(screen.getByText("open-center"));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveClass("sm:max-w-2xl");
    expect(dialog).not.toHaveClass("max-w-none");
    expect(within(dialog).getAllByText("Something failed").length).toBeGreaterThan(0);
    expect(within(dialog).getByTestId("notification-list")).toHaveClass("divide-y", "pr-3");
    expect(within(dialog).getByTestId("notification-list").firstElementChild).not.toHaveClass("rounded-md", "border");

    const levelFilter = within(dialog).getByRole("button", { name: "Level: All levels" });
    expect(levelFilter).toHaveClass("touch-target", "h-8");
    expect(levelFilter).not.toHaveClass("min-h-11", "min-h-12");
    await user.click(levelFilter);
    await user.click(screen.getByRole("checkbox", { name: "Warning" }));
    await user.click(screen.getByRole("checkbox", { name: "Error" }));
    expect(within(dialog).getAllByText("Something failed").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("Context-only warning").length).toBeGreaterThan(0);

    await user.click(within(dialog).getByRole("button", { name: "Level: 2 selected" }));
    const sourceFilter = within(dialog).getByRole("button", { name: "Source: All sources" });
    await user.click(sourceFilter);
    await user.click(screen.getByRole("checkbox", { name: "Chat" }));
    await user.click(screen.getByRole("checkbox", { name: "API" }));
    expect(within(dialog).getAllByText("Something failed").length).toBeGreaterThan(0);
    expect(within(dialog).queryByText("Context-only warning")).not.toBeInTheDocument();

    const clearAllButton = within(dialog).getByRole("button", { name: "Clear all" });
    expect(clearAllButton).toHaveAttribute("title", "Clear all");
    expect(clearAllButton).not.toHaveClass("border");
    await user.click(clearAllButton);
    const confirmDialog = await screen.findByText("Clear all notifications?");
    expect(confirmDialog).toBeInTheDocument();
    const confirmAlert = screen.getByRole("alertdialog");
    expect(within(confirmAlert).getByRole("button", { name: "Clear all" })).toHaveClass("bg-destructive");
    await user.click(requireHtmlElement(screen.getAllByText("Clear all").at(-1)));

    await waitFor(() => {
      expect(within(dialog).getByText("No notifications yet.")).toBeInTheDocument();
    });
  });

  it("dismisses a single item without clearing the rest", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed"));
    await user.click(screen.getByText("seed"));
    await user.click(screen.getByText("open-center"));

    const dialog = await screen.findByRole("dialog");
    const dismissButtons = within(dialog).getAllByLabelText("Dismiss");
    expect(dismissButtons).toHaveLength(2);

    await user.click(dismissButtons[0]);

    await waitFor(() => {
      expect(within(dialog).getAllByLabelText("Dismiss")).toHaveLength(1);
    });
  });

  it("moves focus into the modal on open and closes on Escape", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("open-center"));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toContainElement(requireHtmlElement(document.activeElement));

    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("opens the center from the toast view-details action with the item expanded", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed"));
    expect(screen.getByText("1")).toBeInTheDocument();

    const toastCall = vi.mocked(toast.error).mock.calls[0];
    const action = requireSonnerAction(toastCall?.[1]?.action);
    expect(action).toMatchObject({ label: "View details" });
    Reflect.apply(action.onClick, undefined, [undefined]);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("error.chat.sessionNotFound")).toBeInTheDocument();
    expect(within(dialog).getByText("detail text")).toBeInTheDocument();
  });

  it("shows detail inline in the modal without requiring item expansion", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed"));
    await user.click(screen.getByText("open-center"));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("error.chat.sessionNotFound")).toBeInTheDocument();
    expect(within(dialog).getByText("detail text")).toBeInTheDocument();
  });

  it("keeps detail context visible for notifications without an error code", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(screen.getByText("seed-context-only"));
    await user.click(screen.getByText("open-center"));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("plain detail")).toBeInTheDocument();
    expect(within(dialog).getByText(/"requestId": "req-1"/)).toBeInTheDocument();
  });

  describe("test notification popover", () => {
    it("sends a success test notification toast without recording default history", async () => {
      const user = userEvent.setup();
      render(<Harness />);

      await user.click(screen.getByText("open-center"));
      const center = await screen.findByRole("dialog");
      await user.click(within(center).getByRole("button", { name: "Send test notification" }));
      const popover = requireHtmlElement((await screen.findByText("Test notifications")).closest(".space-y-3"));
      await user.click(within(popover).getByRole("button", { name: "Success" }));

      expect(within(center).queryByText("This is a test success notification.")).not.toBeInTheDocument();
      expect(within(center).getByText("No notifications yet.")).toBeInTheDocument();
      expect(vi.mocked(toast.success)).toHaveBeenCalled();
    });

    it("sends an info test notification toast without recording default history", async () => {
      const user = userEvent.setup();
      render(<Harness />);

      await user.click(screen.getByText("open-center"));
      const center = await screen.findByRole("dialog");

      await user.click(within(center).getByRole("button", { name: "Send test notification" }));
      const popover = requireHtmlElement((await screen.findByText("Test notifications")).closest(".space-y-3"));
      await user.click(within(popover).getByRole("button", { name: "Info" }));
      expect(within(center).queryByText("This is a test info notification.")).not.toBeInTheDocument();
      expect(within(center).getByText("No notifications yet.")).toBeInTheDocument();
      expect(vi.mocked(toast.info)).toHaveBeenCalled();
    });

    it("sends a warning test notification with source settings", async () => {
      const user = userEvent.setup();
      render(<Harness />);

      await user.click(screen.getByText("open-center"));
      const center = await screen.findByRole("dialog");

      await user.click(within(center).getByRole("button", { name: "Send test notification" }));
      const popover = requireHtmlElement((await screen.findByText("Test notifications")).closest(".space-y-3"));
      await user.click(within(popover).getByRole("button", { name: "Warning" }));
      expect(within(center).getAllByText("This is a test warning notification.").length).toBeGreaterThan(0);
      expect(within(center).getByText("This is a sample warning detail without an error code.")).toBeInTheDocument();
      expect(within(center).getByText(/"sampleToken": "\[redacted\]"/)).toBeInTheDocument();
      expect(vi.mocked(toast.warning)).toHaveBeenCalled();
    });

    it("sends an error test notification with detail and redacted context visible inline", async () => {
      const user = userEvent.setup();
      render(<Harness />);

      await user.click(screen.getByText("open-center"));
      const center = await screen.findByRole("dialog");
      await user.click(within(center).getByRole("button", { name: "Send test notification" }));
      const popover = requireHtmlElement((await screen.findByText("Test notifications")).closest(".space-y-3"));
      await user.click(within(popover).getByRole("button", { name: "Error with detail" }));

      expect(within(center).getByText("error.server.internalError")).toBeInTheDocument();
      expect(
        within(center).getByText("This is a sample error detail shown in the notification history."),
      ).toBeInTheDocument();
      expect(within(center).getByText(/"sampleToken": "\[redacted\]"/)).toBeInTheDocument();
    });
  });
});
