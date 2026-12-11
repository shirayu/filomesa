import { act, render, screen, waitFor } from "@testing-library/react";
import { type ReactNode, StrictMode } from "react";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPromiseRejectionEvent } from "@/test/utils/typed-test-fixtures";
import { GlobalErrorNotificationProvider } from "./GlobalErrorNotificationProvider";
import { useNotificationHistory } from "./NotificationProvider";
import { markErrorReported } from "./reportedErrorRegistry";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const HistoryProbe = () => {
  const history = useNotificationHistory();
  return (
    <ul aria-label="history">
      {history.map((item) => (
        <li key={item.id} data-source={item.source} data-detail={item.details?.detail ?? ""}>
          {item.message}
        </li>
      ))}
    </ul>
  );
};

const ThrowingChild = () => {
  throw new Error("render secret token=abc");
};

const RuntimeHarness = ({ children }: { children: ReactNode }) => (
  <GlobalErrorNotificationProvider>
    {children}
    <HistoryProbe />
  </GlobalErrorNotificationProvider>
);

describe("GlobalErrorNotificationProvider", () => {
  beforeEach(() => {
    vi.mocked(toast.error).mockClear();
    vi.spyOn(console, "error").mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("records render errors while showing the boundary fallback", async () => {
    render(
      <RuntimeHarness>
        <ThrowingChild />
      </RuntimeHarness>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith("Something went wrong in the app.", expect.anything()),
    );
  });

  it("records window error events without exposing raw message in the toast", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    act(() => {
      window.dispatchEvent(
        new ErrorEvent("error", {
          error: new Error("raw runtime secret"),
          message: "raw runtime secret",
          filename: "/src/App.tsx",
          lineno: 12,
          colno: 4,
        }),
      );
    });

    await screen.findByText("Something went wrong in the app.");
    expect(toast.error).toHaveBeenCalledWith("Something went wrong in the app.", expect.anything());
    expect(JSON.stringify(vi.mocked(toast.error).mock.calls)).not.toContain("raw runtime secret");
  });

  it("ignores benign ResizeObserver delivery loop window errors", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    let prevented = false;
    act(() => {
      const event = new ErrorEvent("error", {
        message: "ResizeObserver loop completed with undelivered notifications.",
        cancelable: true,
      });
      window.dispatchEvent(event);
      prevented = event.defaultPrevented;
    });

    expect(prevented).toBe(true);
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByLabelText("history").querySelectorAll("li")).toHaveLength(0);
  });

  it("ignores ResizeObserver loop limit window errors reported as Error objects", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    act(() => {
      window.dispatchEvent(
        new ErrorEvent("error", {
          error: new Error("ResizeObserver loop limit exceeded"),
          message: "ResizeObserver loop limit exceeded",
          cancelable: true,
        }),
      );
    });

    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByLabelText("history").querySelectorAll("li")).toHaveLength(0);
  });

  it("records resource load errors dispatched on elements (non-bubbling) via capture phase", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    const img = document.createElement("img");
    img.src = "https://example.com/missing.png";
    document.body.appendChild(img);

    act(() => {
      // Resource load error events don't bubble; only capture-phase listeners on window observe them.
      img.dispatchEvent(new Event("error", { bubbles: false, cancelable: false }));
    });

    await screen.findByText("Something went wrong in the app.");
    expect(toast.error).toHaveBeenCalledWith("Something went wrong in the app.", expect.anything());

    document.body.removeChild(img);
  });

  it("records unhandled rejection events", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    act(() => {
      const event = createPromiseRejectionEvent(new Error("async failure"));
      window.dispatchEvent(event);
    });

    await screen.findByText("Something went wrong in the app.");
    expect(toast.error).toHaveBeenCalledWith("Something went wrong in the app.", expect.anything());
  });

  it("skips a rejection whose reason was already reported via handleError", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    const alreadyReportedError = new Error("chat import failed: SyntaxError in JSON at position 4");
    markErrorReported(alreadyReportedError);

    act(() => {
      const event = createPromiseRejectionEvent(alreadyReportedError);
      window.dispatchEvent(event);
    });

    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByLabelText("history").querySelectorAll("li")).toHaveLength(0);
  });

  it("normalizes an ErrorResponse rejection reason as an api-sourced notification", async () => {
    render(
      <RuntimeHarness>
        <div>ok</div>
      </RuntimeHarness>,
    );

    act(() => {
      const event = createPromiseRejectionEvent({
        error_id: "11111111-1111-4111-8111-111111111111",
        error_code: "error.server.internalError",
        category: "server",
        detail: "unexpected failure",
        context: null,
        workflow_error_policy: null,
      });
      window.dispatchEvent(event);
    });

    await waitFor(() => {
      const items = screen.getByLabelText("history").querySelectorAll("li");
      expect(items).toHaveLength(1);
      expect(items[0]).toHaveAttribute("data-source", "api");
      expect(items[0]).toHaveAttribute("data-detail", "unexpected failure");
    });
  });

  it("cleans up global listeners when mounted under StrictMode", () => {
    const addSpy = vi.spyOn(window, "addEventListener");
    const removeSpy = vi.spyOn(window, "removeEventListener");

    const { unmount } = render(
      <StrictMode>
        <RuntimeHarness>
          <div>ok</div>
        </RuntimeHarness>
      </StrictMode>,
    );

    unmount();

    const addedRuntimeListeners = addSpy.mock.calls.filter(
      ([type]) => type === "error" || type === "unhandledrejection",
    );
    const removedRuntimeListeners = removeSpy.mock.calls.filter(
      ([type]) => type === "error" || type === "unhandledrejection",
    );

    expect(addedRuntimeListeners).toHaveLength(removedRuntimeListeners.length);
    expect(addedRuntimeListeners.length).toBeGreaterThan(0);
  });
});
