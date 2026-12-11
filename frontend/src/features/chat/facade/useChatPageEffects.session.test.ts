import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getLocalActionLedgerEntryForTests,
  registerLocalAction,
  resetLocalActionLedgerForTests,
} from "@/features/chat/sessions/chatLocalActionLedger";
import { buildActionId, buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import { createParams } from "./useChatPageEffects.session.fixtures";

const { applySessionOpenedAutomationMock, WorkflowFailErrorMock } = vi.hoisted(() => ({
  applySessionOpenedAutomationMock: vi.fn(),
  WorkflowFailErrorMock: class WorkflowFailError extends Error {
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

vi.mock("@/features/chat/automation/runtime", () => ({
  applySessionOpenedAutomation: applySessionOpenedAutomationMock,
  WorkflowFailError: WorkflowFailErrorMock,
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { saveSession: vi.fn() },
}));

type EffectParams = Parameters<typeof useChatPageEffects>[0];

describe("useChatPageEffects - session_opened automation", () => {
  beforeEach(() => {
    resetLocalActionLedgerForTests();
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

  it("clears the departed session's local action proof on switch and unmount", () => {
    const firstSessionId = buildSessionId("ledger-session-1");
    const secondSessionId = buildSessionId("ledger-session-2");
    const params = createParams({ sessionId: firstSessionId, currentSessionId: firstSessionId });
    const { rerender, unmount } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    registerLocalAction(firstSessionId, buildActionId("ledger-action-1"), DURABLE_ACTION_KIND.SEND);
    rerender({ ...params, sessionId: secondSessionId, currentSessionId: secondSessionId });

    expect(getLocalActionLedgerEntryForTests(firstSessionId)).toBeUndefined();

    registerLocalAction(secondSessionId, buildActionId("ledger-action-2"), DURABLE_ACTION_KIND.SEND);
    unmount();

    expect(getLocalActionLedgerEntryForTests(secondSessionId)).toBeUndefined();
  });

  afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it("fires page_load session_opened on initial mount", async () => {
    const params = createParams();

    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: params.sessionId,
            is_temp_session: false,
            open_reason: "page_load",
          },
        },
      }),
      workflows: params.workflows,
    });
    expect(params.applySessionOpenedInteractions).toHaveBeenCalledWith({
      selectedWorkflowIds: ["wf-1"],
      debugTrace: [],
      interactions: [],
      notifications: [],
    });
    expect(params.appendActivityLog).toHaveBeenCalledWith({
      kind: "workflow_interaction",
      id: expect.any(String),
      schema_version: 1,
      timestamp: expect.any(String),
      trigger: "trigger.chat.session_opened",
      event: {
        chat: {
          session_id: params.sessionId,
          is_temp_session: false,
          open_reason: "page_load",
        },
      },
      selectedWorkflowIds: ["wf-1"],
      trace: [],
      interactionStates: [],
    });
  });

  it("refires session_opened with new_temp_chat after session switch back to temp chat", async () => {
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    rerender({
      ...params,
      sessionId: buildSessionId("session-1"),
      currentSessionId: buildSessionId("session-1"),
      isTempMode: false,
    });
    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    rerender({ ...params, sessionId: undefined, currentSessionId: undefined, isTempMode: true });
    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith(
      expect.objectContaining({
        event: expect.objectContaining({
          event: expect.objectContaining({
            chat: expect.objectContaining({
              is_temp_session: true,
              open_reason: "new_temp_chat",
            }),
          }),
        }),
      }),
    );
  });

  it("refires session_opened with new_temp_chat when isTempMode changes on same route", async () => {
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: false,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    rerender({ ...params, isTempMode: true });

    await Promise.resolve();

    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: null,
            is_temp_session: true,
            open_reason: "new_temp_chat",
          },
        },
      }),
      workflows: params.workflows,
    });
  });

  it("clears and refires session_opened with new_temp_chat on temp chat transition", async () => {
    const params = createParams();
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    applySessionOpenedAutomationMock.mockClear();

    rerender({ ...params, sessionId: undefined, currentSessionId: undefined, isTempMode: true });

    await Promise.resolve();

    expect(params.clearWorkflowInteractions).toHaveBeenCalledTimes(1);
    expect(applySessionOpenedAutomationMock).toHaveBeenCalledWith({
      event: expect.objectContaining({
        trigger: "trigger.chat.session_opened",
        event: {
          chat: {
            session_id: null,
            is_temp_session: true,
            open_reason: "new_temp_chat",
          },
        },
      }),
      workflows: params.workflows,
    });
  });

  it("does not clear temp chat repeatedly on rerender without session change", async () => {
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();

    expect(params.clearChat).toHaveBeenCalledTimes(1);

    rerender({ ...params, isLoading: false });

    await Promise.resolve();

    expect(params.clearChat).toHaveBeenCalledTimes(1);
  });

  it("clears tempChatTitle on session id transition regardless of triggerReset()", async () => {
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    expect(params.setTempChatTitle).not.toHaveBeenCalled();

    // Simulates ChatSessionList navigation with needsGuard === false: navigate() runs directly
    // without going through triggerReset(), so the session id changes without any explicit reset.
    rerender({
      ...params,
      sessionId: buildSessionId("session-2"),
      currentSessionId: buildSessionId("session-2"),
      isTempMode: false,
    });
    await Promise.resolve();

    expect(params.setTempChatTitle).toHaveBeenCalledWith(null);
  });

  it("does not clear tempChatTitle on rerender within the same temp chat", async () => {
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      isTempMode: true,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();

    rerender({ ...params, isLoading: false });
    await Promise.resolve();

    expect(params.setTempChatTitle).not.toHaveBeenCalled();
  });

  it("session_opened failure notifies error without applying interactions", async () => {
    const params = createParams();
    const workflowError = new WorkflowFailErrorMock("session_opened failed", [buildWorkflowId()], []);
    applySessionOpenedAutomationMock.mockRejectedValueOnce(workflowError);

    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    await Promise.resolve();
    await Promise.resolve();

    expect(params.applySessionOpenedInteractions).not.toHaveBeenCalled();
    expect(params.appendActivityLog).not.toHaveBeenCalled();
    expect(params.notifyError).toHaveBeenCalledTimes(1);
    expect(params.notifyError).toHaveBeenCalledWith({
      source: "workflow",
      message: "session_opened failed",
      retryable: false,
      cause: workflowError,
    });
  });
});
