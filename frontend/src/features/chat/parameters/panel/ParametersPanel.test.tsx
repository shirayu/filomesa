import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { WorkflowManagerToolbar } from "../workflows/WorkflowManagerToolbar";
import { ParametersPanel } from "./ParametersPanel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const sidebarContentMock = vi.fn();

vi.mock("../sidebar/ParametersSidebarContent", () => ({
  ParametersSidebarContent: (props: {
    isPinned?: boolean;
    onPinToggle?: () => void;
    onCollapse?: () => void;
    onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
  }) => {
    sidebarContentMock(props);
    return (
      <div data-testid="parameters-sidebar-content">
        <button
          type="button"
          data-testid={props.isPinned ? "sidebar-header-unpin" : "sidebar-header-pin"}
          onClick={props.onPinToggle}
        >
          pin
        </button>
        <button type="button" data-testid="sidebar-header-collapse" onClick={props.onCollapse}>
          collapse
        </button>
        <WorkflowManagerToolbar
          isEditable={true}
          onExport={vi.fn()}
          onImport={vi.fn().mockResolvedValue(undefined)}
          onNew={vi.fn()}
          onOpenPresets={vi.fn()}
          onOverlayOpenChange={(open) => props.onOverlayOpenChange?.("workflow-manager", open)}
        />
      </div>
    );
  },
}));

const PeekPanelHarness = () => {
  const [isPeekOpen, setIsPeekOpen] = useState(true);
  return (
    <>
      <button type="button" data-testid="reopen-peek" onClick={() => setIsPeekOpen(true)}>
        reopen
      </button>
      <ParametersPanel isPinned={false} isPeekOpen={isPeekOpen} onPeekOpenChange={setIsPeekOpen} />
    </>
  );
};

describe("ParametersPanel", () => {
  it("renders sidebar content when pinned", async () => {
    const { findByTestId } = render(<ParametersPanel isPinned={true} />);

    expect(await findByTestId("parameters-sidebar-content")).toBeInTheDocument();
  });

  it("does not render sidebar content when the rail is idle", () => {
    const { queryByTestId } = render(<ParametersPanel isPinned={false} />);

    expect(queryByTestId("parameters-sidebar-content")).not.toBeInTheDocument();
  });

  it("renders sidebar content when peeked open", async () => {
    const { container, findByTestId } = render(<ParametersPanel isPinned={false} isPeekOpen={true} />);
    const panel = container.firstElementChild;
    if (!panel) throw new Error("parameters panel root is missing");

    expect(panel).toHaveAttribute("data-parameters-panel-state", "peek");
    expect(panel).toHaveClass("w-0");
    expect(await findByTestId("parameters-sidebar-content")).toBeInTheDocument();
  });

  it("pins and collapses through separate callbacks", async () => {
    const onPinnedChange = vi.fn();
    const { container, findByTestId, rerender } = render(
      <ParametersPanel isPinned={false} isPeekOpen={true} onPinnedChange={onPinnedChange} />,
    );

    const content = await findByTestId("parameters-sidebar-content");
    const expandedPanel = screen.getByTestId("chat-parameters-expanded");
    expect(expandedPanel).toHaveClass("absolute");
    fireEvent.click(screen.getByTestId("sidebar-header-pin"));

    expect(onPinnedChange).toHaveBeenCalledWith(true);
    rerender(<ParametersPanel isPinned={true} onPinnedChange={onPinnedChange} />);
    expect(container.firstChild).toHaveAttribute("data-parameters-panel-state", "pinned");
    expect(screen.getByTestId("parameters-sidebar-content")).toBe(content);
    expect(screen.getByTestId("chat-parameters-expanded")).toHaveClass("absolute");

    fireEvent.click(screen.getByTestId("sidebar-header-collapse"));
    expect(onPinnedChange).toHaveBeenLastCalledWith(false);
    rerender(<ParametersPanel isPinned={false} onPinnedChange={onPinnedChange} />);
    expect(container.firstChild).toHaveAttribute("data-parameters-panel-state", "rail");
  });

  it("notifies the peek-open callback when the pointer leaves an unpinned panel", () => {
    const onPeekOpenChange = vi.fn();
    const { container } = render(
      <ParametersPanel isPinned={false} isPeekOpen={true} onPeekOpenChange={onPeekOpenChange} />,
    );
    const panel = container.firstElementChild;
    if (!panel) throw new Error("parameters panel root is missing");

    fireEvent.pointerLeave(panel);

    expect(onPeekOpenChange).toHaveBeenCalledWith(false);
  });

  it("closes the peek after a workflow menu closes when its pointer leave was suppressed", async () => {
    const user = userEvent.setup();
    render(<PeekPanelHarness />);

    const panel = screen.getByTestId("chat-parameters-panel");
    await screen.findByRole("button", { name: "chat.parameters.workflows.presets.button" });
    await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    fireEvent.pointerLeave(panel, { relatedTarget: document.documentElement });
    expect(panel).toHaveAttribute("data-parameters-panel-state", "peek");
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }));
    expect(panel).toHaveAttribute("data-parameters-panel-state", "rail");
  });

  it("keeps the peek open when the pointer returns before the workflow menu closes", async () => {
    const user = userEvent.setup();
    render(<PeekPanelHarness />);

    const panel = screen.getByTestId("chat-parameters-panel");
    await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    fireEvent.pointerLeave(panel, { relatedTarget: document.documentElement });
    fireEvent.pointerEnter(panel, { relatedTarget: document.documentElement });
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }));

    expect(panel).toHaveAttribute("data-parameters-panel-state", "peek");
  });

  it("clears the overlay hold after an explicit collapse and the next peek", async () => {
    const user = userEvent.setup();
    render(<PeekPanelHarness />);

    const panel = screen.getByTestId("chat-parameters-panel");
    await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("sidebar-header-collapse"));
    expect(panel).toHaveAttribute("data-parameters-panel-state", "rail");

    await user.click(screen.getByTestId("reopen-peek"));
    fireEvent.pointerLeave(panel, { relatedTarget: document.documentElement });

    expect(panel).toHaveAttribute("data-parameters-panel-state", "rail");
  });

  it("clears the overlay hold when the pin state changes", async () => {
    const user = userEvent.setup();
    const onPeekOpenChange = vi.fn();
    const { rerender } = render(
      <ParametersPanel isPinned={false} isPeekOpen={true} onPeekOpenChange={onPeekOpenChange} />,
    );

    await user.click(await screen.findByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    rerender(<ParametersPanel isPinned={true} isPeekOpen={true} onPeekOpenChange={onPeekOpenChange} />);
    rerender(<ParametersPanel isPinned={false} isPeekOpen={true} onPeekOpenChange={onPeekOpenChange} />);
    fireEvent.pointerLeave(screen.getByTestId("chat-parameters-panel"), {
      relatedTarget: document.documentElement,
    });

    expect(onPeekOpenChange).toHaveBeenCalledWith(false);
  });

  it("does not notify the peek-open callback when the pointer leaves a pinned panel", () => {
    const onPeekOpenChange = vi.fn();
    const { container } = render(<ParametersPanel isPinned={true} onPeekOpenChange={onPeekOpenChange} />);
    const panel = container.firstElementChild;
    if (!panel) throw new Error("parameters panel root is missing");

    fireEvent.pointerLeave(panel);

    expect(onPeekOpenChange).not.toHaveBeenCalled();
  });

  it("applies className to container", () => {
    const { container } = render(<ParametersPanel isPinned={false} className="custom-class" />);

    expect(container.firstChild).toHaveClass("custom-class");
  });

  it("passes activity log props to sidebar content", async () => {
    const logs = [
      {
        kind: "error" as const,
        id: "error-1",
        timestamp: "2026-01-01T00:00:00.000Z",
        source: "stream" as const,
        message: "stream failed",
        errorName: "error.chat.general" as const,
      },
    ];
    const clearActivityLogs = vi.fn();

    const { findByTestId } = render(
      <ParametersPanel isPinned={true} tabs={{ activity: { logs, clearLogs: clearActivityLogs } }} />,
    );

    await findByTestId("parameters-sidebar-content");
    expect(sidebarContentMock).toHaveBeenCalledWith(
      expect.objectContaining({ tabs: expect.objectContaining({ activity: { logs, clearLogs: clearActivityLogs } }) }),
    );
  });

  it("applies the pinned and rail width classes", () => {
    const { container, rerender } = render(<ParametersPanel isPinned={true} />);
    expect(container.firstChild).toHaveClass("w-80");

    rerender(<ParametersPanel isPinned={false} />);
    expect(container.firstChild).toHaveClass("w-0");
  });

  it("shows a loading placeholder while content is not ready", async () => {
    let idleCb: (() => void) | null = null;
    let idleOptions: IdleRequestOptions | undefined;
    vi.stubGlobal("requestIdleCallback", (cb: () => void, options?: IdleRequestOptions) => {
      idleCb = cb;
      idleOptions = options;
      return 1;
    });
    vi.stubGlobal("cancelIdleCallback", vi.fn());

    const { queryByTestId } = render(<ParametersPanel isPinned={true} />);
    expect(queryByTestId("parameters-sidebar-content")).not.toBeInTheDocument();
    expect(idleOptions).toEqual({ timeout: 120 });

    await act(async () => {
      idleCb?.();
    });
    expect(screen.getByTestId("parameters-sidebar-content")).toBeInTheDocument();

    vi.unstubAllGlobals();
  });

  it("shows a loading placeholder until the fallback timer fires", async () => {
    vi.stubGlobal("requestIdleCallback", undefined);
    vi.useFakeTimers();

    const { queryByTestId } = render(<ParametersPanel isPinned={true} />);
    expect(queryByTestId("parameters-sidebar-content")).not.toBeInTheDocument();

    await act(async () => {
      vi.runAllTimers();
    });
    expect(screen.getByTestId("parameters-sidebar-content")).toBeInTheDocument();

    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("clears content when the pinned panel becomes idle", async () => {
    let idleCb: (() => void) | null = null;
    vi.stubGlobal("requestIdleCallback", (cb: () => void) => {
      idleCb = cb;
      return 1;
    });
    vi.stubGlobal("cancelIdleCallback", vi.fn());

    const { queryByTestId, rerender } = render(<ParametersPanel isPinned={true} />);
    await act(async () => {
      idleCb?.();
    });
    expect(screen.getByTestId("parameters-sidebar-content")).toBeInTheDocument();

    rerender(<ParametersPanel isPinned={false} />);
    expect(queryByTestId("parameters-sidebar-content")).not.toBeInTheDocument();

    vi.unstubAllGlobals();
  });
});
