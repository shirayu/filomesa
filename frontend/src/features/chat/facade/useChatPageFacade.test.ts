import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowUiActionAutomationResult } from "@/features/chat/automation/runtime";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import { useChatPageFacade } from "./useChatPageFacade";

const {
  applyWorkflowUiActionAutomationMock,
  useChatPageStateMock,
  useChatPageHandlersMock,
  useChatPagePropsMock,
  registerResetHandlerMock,
  resetSaveActionMock,
  setSaveActionMock,
  deletePendingKeysMock,
} = vi.hoisted(() => ({
  applyWorkflowUiActionAutomationMock: vi.fn(),
  useChatPageStateMock: vi.fn(),
  useChatPageHandlersMock: vi.fn(),
  useChatPagePropsMock: vi.fn(),
  registerResetHandlerMock: vi.fn(),
  resetSaveActionMock: vi.fn(),
  setSaveActionMock: vi.fn(),
  deletePendingKeysMock: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/features/chat/automation/runtime", () => ({
  applyWorkflowUiActionAutomation: applyWorkflowUiActionAutomationMock,
}));

vi.mock("./useChatPageState", () => ({
  useChatPageState: useChatPageStateMock,
}));

vi.mock("./useChatPageHandlers", () => ({
  useChatPageHandlers: useChatPageHandlersMock,
}));

vi.mock("./useChatPageModelChoice", () => ({
  useChatPageModelChoice: () => ({}),
}));

vi.mock("./useChatPageProps", () => ({
  useChatPageProps: useChatPagePropsMock,
}));

vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({
    registerResetHandler: registerResetHandlerMock,
  }),
}));

vi.mock("@/hooks/useTempChatSaveAction", () => ({
  useTempChatSaveAction: () => ({
    setSaveAction: setSaveActionMock,
    resetSaveAction: resetSaveActionMock,
  }),
}));

vi.mock("@/features/chat/hooks/usePendingMediaCleanup", () => ({
  usePendingMediaCleanup: () => ({
    deletePendingKeys: deletePendingKeysMock,
    flushPendingDeleteKeys: vi.fn(),
  }),
}));

const makeStateWith = (overrides: {
  allMessages?: object[];
  messages?: object[];
  selectedModel?: string | null;
  sessionId?: string;
  isTempMode?: boolean;
  tempChatTitle?: string | null;
  sessionMeta?: { title?: string | null };
  applyUiActionInteractions?: ReturnType<typeof vi.fn>;
  appendActivityLog?: ReturnType<typeof vi.fn>;
  fillComposerText?: ReturnType<typeof vi.fn>;
  clearChat?: ReturnType<typeof vi.fn>;
}) => ({
  meta: { isLoadingHistory: false, sessionMeta: overrides.sessionMeta },
  chat: {
    actions: { clearChat: overrides.clearChat ?? vi.fn() },
    data: {
      allMessages: overrides.allMessages ?? [],
      messages: overrides.messages ?? [],
      isLoading: false,
    },
  },
  models: { selectedModel: overrides.selectedModel ?? null },
  session: {
    isSavingTempChat: false,
    isTempMode: overrides.isTempMode ?? false,
    saveTempChat: vi.fn(),
    setTempChatTitle: vi.fn(),
    tempChatTitle: overrides.tempChatTitle ?? null,
    sessionId: overrides.sessionId ?? "session-1",
  },
  params: {
    chatParams: { temperature: 0.7 },
    workingPromptConfig: null,
    workflowManager: { workflows: [] },
    workflowInteractions: [],
    applyUiActionInteractions: overrides.applyUiActionInteractions ?? vi.fn(),
    appendActivityLog: overrides.appendActivityLog ?? vi.fn(),
    onNotification: vi.fn(),
    fillComposerTextRef: { current: overrides.fillComposerText ?? vi.fn() },
  },
});

describe("useChatPageFacade reset handler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useChatPageHandlersMock.mockReturnValue({ hasBranchNavigatorContent: () => false });
    useChatPagePropsMock.mockReturnValue({});
  });

  it("reset handler deletes pending media asset IDs from sent messages with images on TempChat reset", () => {
    const pendingKey = "11111111-1111-4111-8111-111111111111";
    const messagesWithImage = [
      {
        role: "user",
        parts: [
          { type: "text", text: "check this image" },
          {
            type: "image",
            media_type: "image/jpeg",
            media_asset_id: pendingKey,
          },
        ],
      },
    ];

    let capturedResetHandler: (() => void) | null = null;
    registerResetHandlerMock.mockImplementation((handler: () => void) => {
      capturedResetHandler = handler;
      return () => {};
    });

    const clearChatMock = vi.fn();
    useChatPageStateMock.mockReturnValue(
      makeStateWith({
        allMessages: messagesWithImage,
        messages: messagesWithImage,
        clearChat: clearChatMock,
      }),
    );

    renderHook(() => useChatPageFacade());

    expect(capturedResetHandler).not.toBeNull();

    act(() => {
      capturedResetHandler!();
    });

    expect(clearChatMock).toHaveBeenCalled();
    expect(deletePendingKeysMock).toHaveBeenCalledWith([pendingKey]);
  });
});

describe("useChatPageFacade", () => {
  it("cleans React performance measures after chat renders and page unmount", () => {
    const originalPerformance = globalThis.performance;
    const measure: PerformanceEntry = {
      name: "\u200bChatPage",
      entryType: "measure",
      startTime: 0,
      duration: 1,
      toJSON: () => ({}),
    };
    const getEntriesByType = vi.fn().mockReturnValue([measure]);
    const clearMeasures = vi.fn();
    Object.defineProperty(globalThis, "performance", {
      configurable: true,
      value: Object.assign(Object.create(originalPerformance), { getEntriesByType, clearMeasures }),
    });

    try {
      useChatPageStateMock.mockReturnValue(makeStateWith({}));
      const { rerender, unmount } = renderHook(() => useChatPageFacade());
      const callsAfterInitialRender = clearMeasures.mock.calls.length;

      rerender();
      expect(clearMeasures.mock.calls.length).toBeGreaterThan(callsAfterInitialRender);
      expect(clearMeasures).toHaveBeenLastCalledWith("\u200bChatPage");

      const callsBeforeUnmount = clearMeasures.mock.calls.length;
      unmount();
      expect(clearMeasures.mock.calls.length).toBeGreaterThan(callsBeforeUnmount);
    } finally {
      Object.defineProperty(globalThis, "performance", {
        configurable: true,
        value: originalPerformance,
      });
    }
  });

  it("projects the temporary title only while temporary mode is active", () => {
    useChatPageStateMock.mockReturnValue(makeStateWith({ isTempMode: false, tempChatTitle: "Stale temporary title" }));

    const { result } = renderHook(() => useChatPageFacade());

    expect(result.current.pageTitle).toBe("chat.actions.newChat");
  });

  it("never leaks tempChatTitle or session content into the temp chat page title", () => {
    // Temp chats are not persisted, so document.title must never reflect conversation
    // content (which would otherwise leak into browser history).
    useChatPageStateMock.mockReturnValue(
      makeStateWith({
        isTempMode: true,
        tempChatTitle: "Temporary title",
        sessionMeta: { title: "Persisted title" },
        allMessages: [],
      }),
    );

    const { result } = renderHook(() => useChatPageFacade());

    expect(result.current.pageTitle).toBe("chat.actions.newTempChat");
  });

  it("shows the in-progress temp chat label once messages exist, still without leaking content", () => {
    useChatPageStateMock.mockReturnValue(
      makeStateWith({
        isTempMode: true,
        tempChatTitle: "Temporary title",
        allMessages: [{ role: "user", parts: [{ type: "text", text: "hi" }] }],
      }),
    );

    const { result } = renderHook(() => useChatPageFacade());

    expect(result.current.pageTitle).toBe("chat.actions.tempChatInProgress");
  });

  it("keeps the previous session title while switching sessions until the new title resolves", () => {
    useChatPageStateMock.mockReturnValue(
      makeStateWith({ isTempMode: false, sessionId: "session-1", sessionMeta: { title: "Session One" } }),
    );

    const { result, rerender } = renderHook(() => useChatPageFacade());
    expect(result.current.pageTitle).toBe("Session One");

    // Switching to session-2: its title has not resolved yet (sessionMeta reset to undefined).
    useChatPageStateMock.mockReturnValue(
      makeStateWith({ isTempMode: false, sessionId: "session-2", sessionMeta: undefined }),
    );
    rerender();
    expect(result.current.pageTitle).toBe("Session One");

    // session-2's title resolves.
    useChatPageStateMock.mockReturnValue(
      makeStateWith({ isTempMode: false, sessionId: "session-2", sessionMeta: { title: "Session Two" } }),
    );
    rerender();
    expect(result.current.pageTitle).toBe("Session Two");
  });

  it("passes active branch messages (not allMessages) as requestMessages for workflow_ui_action", async () => {
    const activeBranchMessages = [
      { role: "user", parts: [{ type: "text", text: "hello" }] },
      { role: "assistant", parts: [{ type: "text", text: "hi there" }] },
    ];
    const allMessages = [
      { role: "user", parts: [{ type: "text", text: "old branch message" }] },
      ...activeBranchMessages,
    ];
    applyWorkflowUiActionAutomationMock.mockResolvedValue({
      selectedWorkflowIds: [],
      debugTrace: [],
      targetWorkflowId: buildWorkflowId("wf-1"),
      interactions: [],
      composerActions: [],
      notifications: [],
    });
    useChatPageHandlersMock.mockReturnValue({ hasBranchNavigatorContent: () => false });
    useChatPagePropsMock.mockReturnValue({});
    useChatPageStateMock.mockReturnValue(
      makeStateWith({ allMessages, messages: activeBranchMessages, selectedModel: "gpt-4o-mini" }),
    );

    const { result } = renderHook(() => useChatPageFacade());
    await act(async () => {
      await result.current.handleWorkflowUiAction({
        workflow_id: buildWorkflowId("wf-1"),
        interaction_id: trustedWorkflowInteractionId("btn"),
        interaction_kind: "action",
        component: "button",
        event_kind: "action_clicked",
      });
    });

    expect(applyWorkflowUiActionAutomationMock).toHaveBeenCalledWith(
      expect.objectContaining({
        event: expect.objectContaining({
          event: expect.objectContaining({
            chat: expect.objectContaining({ selected_model: "gpt-4o-mini" }),
            request: {
              messages: [
                { role: "user", text_content: "hello", parts: [{ type: "text", text: "hello" }] },
                { role: "assistant", text_content: "hi there", parts: [{ type: "text", text: "hi there" }] },
              ],
            },
          }),
        }),
      }),
    );
  });

  it("appends workflow_interaction activity log after UI action automation", async () => {
    const applyUiActionInteractions = vi.fn();
    const appendActivityLog = vi.fn();
    const fillComposerText = vi.fn();
    const automationResult: WorkflowUiActionAutomationResult = {
      selectedWorkflowIds: [buildWorkflowId("wf-1")],
      debugTrace: [],
      targetWorkflowId: buildWorkflowId("wf-1"),
      interactions: [],
      composerActions: [{ text: "Draft reply" }],
      notifications: [],
    };

    applyWorkflowUiActionAutomationMock.mockResolvedValue(automationResult);
    useChatPageHandlersMock.mockReturnValue({ hasBranchNavigatorContent: () => false });
    useChatPagePropsMock.mockReturnValue({});
    useChatPageStateMock.mockReturnValue(
      makeStateWith({ applyUiActionInteractions, appendActivityLog, fillComposerText, selectedModel: "gpt-4o-mini" }),
    );

    const { result } = renderHook(() => useChatPageFacade());

    await act(async () => {
      await result.current.handleWorkflowUiAction({
        workflow_id: buildWorkflowId("wf-1"),
        interaction_id: trustedWorkflowInteractionId("interaction-1"),
        interaction_kind: "action",
        component: "button",
        event_kind: "action_clicked",
      });
    });

    expect(applyWorkflowUiActionAutomationMock).toHaveBeenCalledWith(
      expect.objectContaining({
        event: expect.objectContaining({
          event: expect.objectContaining({
            request: { messages: [] },
          }),
        }),
      }),
    );
    expect(applyUiActionInteractions).toHaveBeenCalledWith(buildWorkflowId("wf-1"), [], true);
    expect(fillComposerText).toHaveBeenCalledWith("Draft reply");
    expect(appendActivityLog).toHaveBeenCalledWith({
      kind: "workflow_interaction",
      id: expect.any(String),
      schema_version: 1,
      timestamp: expect.any(String),
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("wf-1"),
          interaction_id: "interaction-1",
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: null,
          values: null,
          payload: null,
        },
        chat: {
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.7 },
          chat_prompt_config: null,
          session_id: "session-1",
          message_id: null,
        },
        request: {
          messages: [],
        },
      },
      selectedWorkflowIds: [buildWorkflowId("wf-1")],
      trace: [],
      interactionStates: [{ workflow_id: buildWorkflowId("wf-1"), interactions: [] }],
    });
  });

  it("notifies and skips automation instead of throwing when no model is selected", async () => {
    const onNotification = vi.fn();
    useChatPageHandlersMock.mockReturnValue({ hasBranchNavigatorContent: () => false });
    useChatPagePropsMock.mockReturnValue({});
    useChatPageStateMock.mockReturnValue({
      ...makeStateWith({ selectedModel: null }),
      params: { ...makeStateWith({ selectedModel: null }).params, onNotification },
    });

    const { result } = renderHook(() => useChatPageFacade());

    await act(async () => {
      await result.current.handleWorkflowUiAction({
        workflow_id: buildWorkflowId("wf-1"),
        interaction_id: trustedWorkflowInteractionId("interaction-1"),
        interaction_kind: "action",
        component: "button",
        event_kind: "action_clicked",
      });
    });

    expect(applyWorkflowUiActionAutomationMock).not.toHaveBeenCalled();
    expect(onNotification).toHaveBeenCalledWith({
      level: "warning",
      messageKey: "chat.workflow.actionRequiresModel",
    });
  });
});
