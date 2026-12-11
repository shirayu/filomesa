import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import { createParams, createSessionOpenedWorkflow } from "./useChatPageEffects.session.fixtures";

const { applySessionOpenedAutomationMock } = vi.hoisted(() => ({
  applySessionOpenedAutomationMock: vi.fn(),
}));

vi.mock("@/features/chat/automation/runtime", () => ({
  applySessionOpenedAutomation: applySessionOpenedAutomationMock,
  WorkflowFailError: class WorkflowFailError extends Error {
    constructor(
      message: string,
      readonly selectedWorkflowIds: WorkflowId[] = [],
      readonly debugTrace: unknown[] = [],
    ) {
      super(message);
      this.name = "WorkflowFailError";
    }
  },
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { saveSession: vi.fn() },
}));

type EffectParams = Parameters<typeof useChatPageEffects>[0];

describe("useChatPageEffects - session_opened workflow reruns", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      return window.setTimeout(() => callback(performance.now()), 16);
    });
    vi.stubGlobal("cancelAnimationFrame", (handle: number) => {
      window.clearTimeout(handle);
    });
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation(() => ({
        matches: true,
        media: "(min-width: 1024px)",
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
    applySessionOpenedAutomationMock.mockResolvedValue({
      selectedWorkflowIds: ["wf-1"],
      debugTrace: [],
      interactions: [],
      notifications: [],
    });
  });

  afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("reruns session_opened when workflows load after initial mount", async () => {
    const initialParams = createParams({ workflows: [] });
    const loadedWorkflows = [createSessionOpenedWorkflow("wf-1")];
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: initialParams,
    });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(1);
    expect(applySessionOpenedAutomationMock).toHaveBeenLastCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: buildSessionId("session-1"),
            is_temp_session: false,
            open_reason: "page_load",
          },
        },
      }),
      workflows: [],
    });

    rerender({ ...initialParams, workflows: loadedWorkflows });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(2);
    expect(applySessionOpenedAutomationMock).toHaveBeenLastCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: buildSessionId("session-1"),
            is_temp_session: false,
            open_reason: "page_load",
          },
        },
      }),
      workflows: loadedWorkflows,
    });
  });

  it("reruns session_opened when an additional enabled session_opened workflow appears", async () => {
    const initialWorkflows = [createSessionOpenedWorkflow("wf-1", true), createSessionOpenedWorkflow("wf-2", false)];
    const params = createParams({ workflows: initialWorkflows });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(1);

    rerender({
      ...params,
      workflows: [createSessionOpenedWorkflow("wf-1", true), createSessionOpenedWorkflow("wf-2", true)],
    });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(2);
  });

  it("waits for workflow URL sync to finish before firing session_opened", async () => {
    const params = createParams({
      isWorkflowSyncPending: true,
      workflows: [createSessionOpenedWorkflow("wf-1", true)],
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).not.toHaveBeenCalled();

    rerender({ ...params, isWorkflowSyncPending: false });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(1);
    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: buildSessionId("session-1"),
            is_temp_session: false,
            open_reason: "page_load",
          },
        },
      }),
      workflows: params.workflows,
    });
  });

  it("re-fires session_opened when the previous Promise was cancelled mid-flight", async () => {
    const params = createParams({
      sessionId: buildSessionId("session-1"),
      currentSessionId: buildSessionId("session-1"),
      isTempMode: false,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    let resolveSecond!: (v: {
      selectedWorkflowIds: WorkflowId[];
      debugTrace: unknown[];
      interactions: unknown[];
      notifications: unknown[];
    }) => void;
    applySessionOpenedAutomationMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveSecond = resolve;
      }),
    );

    rerender({ ...params, sessionId: undefined, currentSessionId: undefined, isTempMode: true });
    rerender({
      ...params,
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
      isWorkflowSyncPending: true,
    });
    rerender({
      ...params,
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
      isWorkflowSyncPending: false,
    });

    resolveSecond({ selectedWorkflowIds: [], debugTrace: [], interactions: [], notifications: [] });
    await Promise.resolve();
    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledTimes(2);
    const lastCall = applySessionOpenedAutomationMock.mock.calls[1][0];
    expect(lastCall.event.event.chat.is_temp_session).toBe(true);
    expect(lastCall.event.event.chat.open_reason).toBe("new_temp_chat");
  });

  it("calls onNotification once per notification when result.notifications is non-empty", async () => {
    const params = createParams();
    applySessionOpenedAutomationMock.mockResolvedValueOnce({
      selectedWorkflowIds: ["wf-1"],
      debugTrace: [],
      interactions: [],
      notifications: [
        { level: "info", message: "Session started" },
        { level: "warning", message: "Low credits" },
      ],
    });

    renderHook(() => useChatPageEffects(params));

    await Promise.resolve();

    expect(params.onNotification).toHaveBeenCalledTimes(2);
    expect(params.onNotification).toHaveBeenNthCalledWith(1, { level: "info", message: "Session started" });
    expect(params.onNotification).toHaveBeenNthCalledWith(2, { level: "warning", message: "Low credits" });
    expect(params.applySessionOpenedInteractions).toHaveBeenCalledTimes(1);
    expect(params.appendActivityLog).toHaveBeenCalledTimes(1);
  });

  it("clears prior interactions and reruns session_opened on session switch", async () => {
    const params = createParams();
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    rerender({ ...params, sessionId: buildSessionId("session-2"), currentSessionId: buildSessionId("session-2") });

    await Promise.resolve();

    expect(params.clearWorkflowInteractions).toHaveBeenCalledTimes(1);
    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: buildSessionId("session-2"),
            is_temp_session: false,
            open_reason: "session_switch",
          },
        },
      }),
      workflows: params.workflows,
    });
  });
});
