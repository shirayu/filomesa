import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useNavigationLeaveGuard } from "./useNavigationLeaveGuard";

const GuardHarness = ({
  enabled = true,
  interceptHistory = false,
  onBeforeLeave = () => undefined,
  onNavigate = () => undefined,
}: {
  enabled?: boolean;
  interceptHistory?: boolean;
  onBeforeLeave?: () => void;
  onNavigate?: () => void;
}) => {
  const guard = useNavigationLeaveGuard({ enabled, interceptHistory });

  return (
    <div>
      <button type="button" onClick={() => guard.requestLeave(onNavigate)}>
        navigate
      </button>
      <button type="button" onClick={() => guard.confirmLeave(onBeforeLeave)}>
        confirm
      </button>
      <button type="button" onClick={guard.cancelLeave}>
        cancel
      </button>
      {guard.isLeaveConfirmationOpen ? <div role="alertdialog">confirm leave</div> : null}
    </div>
  );
};

describe("useNavigationLeaveGuard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("runs programmatic navigation immediately when disabled", async () => {
    const user = userEvent.setup();
    const navigate = vi.fn();

    render(<GuardHarness enabled={false} onNavigate={navigate} />);

    await user.click(screen.getByRole("button", { name: "navigate" }));

    expect(navigate).toHaveBeenCalledOnce();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("waits for confirmation before running programmatic navigation when enabled", async () => {
    const user = userEvent.setup();
    const beforeLeave = vi.fn();
    const navigate = vi.fn();

    render(<GuardHarness onBeforeLeave={beforeLeave} onNavigate={navigate} />);

    await user.click(screen.getByRole("button", { name: "navigate" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "confirm" }));

    expect(beforeLeave).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledOnce();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("opens confirmation on browser history pop and proceeds with history.back after confirmation", async () => {
    const user = userEvent.setup();
    const backSpy = vi.spyOn(window.history, "back").mockImplementation(() => undefined);

    render(<GuardHarness interceptHistory />);

    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"));
    });

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    backSpy.mockClear();

    await user.click(screen.getByRole("button", { name: "confirm" }));

    expect(backSpy).toHaveBeenCalledOnce();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });
});
