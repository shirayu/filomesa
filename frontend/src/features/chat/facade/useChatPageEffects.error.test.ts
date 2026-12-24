import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  createMockSaveStatusController,
  createTestQueryClient,
  createTestUserSetting,
} from "./useChatPageEffects.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

type EffectParams = Parameters<typeof useChatPageEffects>[0];

const buildMessage = (
  id: string,
  parentChatMessageId: string | null,
  role: Message["role"],
  content: string,
): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text: content }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: parentChatMessageId ? buildMessageId(parentChatMessageId) : null,
  created_at: "2026-02-20T00:00:00Z",
  isStreaming: false,
});

const createParams = (overrides: Partial<EffectParams> = {}): EffectParams => {
  const defaultMessages = [
    buildMessage("root", null, "user", "root"),
    buildMessage("child1", "root", "assistant", "old assistant"),
  ];

  return {
    sessionId: buildSessionId("session-1"),
    workflows: [],
    isWorkflowSyncPending: false,
    historyData: undefined,
    clearChat: vi.fn(),
    setCurrentSessionId: vi.fn(),
    setTempChatTitle: vi.fn(),
    applySessionOpenedInteractions: vi.fn(),
    clearWorkflowInteractions: vi.fn(),
    loadChatHistory: vi.fn(),
    pendingActiveMessageIdAfterDeleteRef: { current: undefined },
    preservedActiveMessageIdRef: { current: undefined },
    isLoading: false,
    isTempMode: false,
    allMessages: defaultMessages,
    activeMessageId: buildMessageId("child1"),
    applyCanonicalMessage: vi.fn(),
    queryClient: createTestQueryClient(),
    navigate: vi.fn(),
    setting: createTestUserSetting({
      settings: { chat: { title_generation: { auto_title_generation_enabled: false } } },
    }),
    triggerSavedSession: vi.fn(),
    triggerTempSession: vi.fn(),
    saveStatusController: createMockSaveStatusController(),
    currentSessionId: buildSessionId("session-1"),
    selectedModel: trustedWireModelId("model-1"),
    syncWithRunningModels: vi.fn(),
    runningModels: new Set<WireModelId>(),
    error: null,
    notifyError: vi.fn(),
    onAutoSaveError: vi.fn(),
    setIsParametersSidebarOpen: vi.fn(),
    appendActivityLog: vi.fn(),
    clearActivityLogs: vi.fn(),
    clearError: vi.fn(),
    onNotification: vi.fn(),
    ...overrides,
  };
};

describe("useChatPageEffects – error effect", () => {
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
  });

  afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  describe("notifyError", () => {
    it("calls notifyError with OperationError when error state is set", () => {
      const notifyError = vi.fn();
      const error: OperationError = {
        source: "stream",
        message: "Stream failed",
        retryable: false,
      };
      const params = createParams({ notifyError, error });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(notifyError).toHaveBeenCalledTimes(1);
      expect(notifyError).toHaveBeenCalledWith(error);
    });

    it("does not call notifyError when error is null", () => {
      const notifyError = vi.fn();
      const params = createParams({ notifyError, error: null });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(notifyError).not.toHaveBeenCalled();
    });

    it("calls notifyError again when error object changes", () => {
      const notifyError = vi.fn();
      const firstError: OperationError = {
        source: "stream",
        message: "First error",
        retryable: false,
      };
      const secondError: OperationError = {
        source: "api",
        message: "Second error",
        retryable: false,
      };
      const params = createParams({ notifyError, error: firstError });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(notifyError).toHaveBeenCalledTimes(1);
      expect(notifyError).toHaveBeenCalledWith(firstError);

      rerender({ ...params, error: secondError });

      expect(notifyError).toHaveBeenCalledTimes(2);
      expect(notifyError).toHaveBeenCalledWith(secondError);
    });

    it("does not call notifyError again for the same error reference on rerender", () => {
      const notifyError = vi.fn();
      const error: OperationError = {
        source: "stream",
        message: "Stream failed",
        retryable: false,
      };
      const params = createParams({ notifyError, error });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(notifyError).toHaveBeenCalledTimes(1);

      rerender({ ...params, error });

      expect(notifyError).toHaveBeenCalledTimes(1);
    });
  });

  describe("appendActivityLog", () => {
    it("records the closed client code and safe detail without generic detail or context", () => {
      const appendActivityLog = vi.fn();
      const error: OperationError = {
        source: "client",
        code: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        message: "The chat request has invalid settings.",
        detail: "raw Zod issue JSON sentinel-user-content sentinel-credential",
        safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
        context: { request: "sentinel-user-content", credential: "sentinel-credential" },
        retryable: false,
      };
      const params = createParams({ appendActivityLog, error });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), { initialProps: params });

      const entry = appendActivityLog.mock.calls[0]?.[0];
      expect(entry).toMatchObject({
        kind: "error",
        source: "client",
        message: "The chat request has invalid settings.",
        errorName: "error.chat.general",
        clientErrorCode: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
      });
      expect(entry).not.toHaveProperty("context");
      expect(entry).not.toHaveProperty("detail");
      expect(JSON.stringify(entry)).not.toContain("sentinel-user-content");
      expect(JSON.stringify(entry)).not.toContain("sentinel-credential");
      expect(JSON.stringify(entry)).not.toContain("raw Zod issue JSON");
    });

    it("calls appendActivityLog with ErrorActivityLogEntry when non-workflow error is set", () => {
      const appendActivityLog = vi.fn();
      const error: OperationError = {
        source: "stream",
        message: "Stream failed",
        retryable: false,
        code: "error.chat.general",
      };
      const params = createParams({ appendActivityLog, error });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(appendActivityLog).toHaveBeenCalledTimes(1);
      expect(appendActivityLog).toHaveBeenCalledWith({
        kind: "error",
        id: expect.any(String),
        timestamp: expect.any(String),
        source: "stream",
        message: "Stream failed",
        errorName: "error.chat.general",
      });
    });

    it("uses 'Error' as errorName when error.code is undefined", () => {
      const appendActivityLog = vi.fn();
      const error: OperationError = {
        source: "api",
        message: "API failed",
        retryable: false,
      };
      const params = createParams({ appendActivityLog, error });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(appendActivityLog).toHaveBeenCalledWith(expect.objectContaining({ errorName: "error.chat.general" }));
    });

    it("does not call appendActivityLog when error.source is 'workflow'", () => {
      const appendActivityLog = vi.fn();
      const error: OperationError = {
        source: "workflow",
        message: "Workflow failed",
        retryable: false,
      };
      const params = createParams({ appendActivityLog, error });

      renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(appendActivityLog).not.toHaveBeenCalled();
    });

    it("does not call appendActivityLog again for the same error reference on rerender", () => {
      const appendActivityLog = vi.fn();
      const error: OperationError = {
        source: "stream",
        message: "Stream failed",
        retryable: false,
      };
      const params = createParams({ appendActivityLog, error });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(appendActivityLog).toHaveBeenCalledTimes(1);

      rerender({ ...params, error });

      expect(appendActivityLog).toHaveBeenCalledTimes(1);
    });

    it("calls appendActivityLog again when error object changes", () => {
      const appendActivityLog = vi.fn();
      const firstError: OperationError = {
        source: "stream",
        message: "First error",
        retryable: false,
      };
      const secondError: OperationError = {
        source: "api",
        message: "Second error",
        retryable: false,
      };
      const params = createParams({ appendActivityLog, error: firstError });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(appendActivityLog).toHaveBeenCalledTimes(1);

      rerender({ ...params, error: secondError });

      expect(appendActivityLog).toHaveBeenCalledTimes(2);
      expect(appendActivityLog).toHaveBeenLastCalledWith(
        expect.objectContaining({ source: "api", message: "Second error" }),
      );
    });
  });

  describe("session change reset", () => {
    it("clears activity logs and error state when sessionId changes", () => {
      const clearActivityLogs = vi.fn();
      const clearError = vi.fn();
      const params = createParams({ sessionId: buildSessionId("session-a"), clearActivityLogs, clearError });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      expect(clearActivityLogs).not.toHaveBeenCalled();
      expect(clearError).not.toHaveBeenCalled();

      rerender({ ...params, sessionId: buildSessionId("session-b") });

      expect(clearActivityLogs).toHaveBeenCalledTimes(1);
      expect(clearError).toHaveBeenCalledTimes(1);
    });

    it("does not clear activity logs when only historyData changes for the same session", () => {
      const clearActivityLogs = vi.fn();
      const clearError = vi.fn();
      const params = createParams({
        sessionId: buildSessionId("session-a"),
        clearActivityLogs,
        clearError,
        historyData: buildChatHistoryResponse({ id: buildSessionId("session-a") }, []),
      });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      rerender({
        ...params,
        historyData: buildChatHistoryResponse({ id: buildSessionId("session-a") }, [
          buildMessage("next", null, "user", "next"),
        ]),
      });

      expect(clearActivityLogs).not.toHaveBeenCalled();
      expect(clearError).not.toHaveBeenCalled();
    });

    it("clears activity logs and error state when leaving a saved session", () => {
      const clearActivityLogs = vi.fn();
      const clearError = vi.fn();
      const params = createParams({ sessionId: buildSessionId("session-a"), clearActivityLogs, clearError });

      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      rerender({ ...params, sessionId: undefined });

      expect(clearActivityLogs).toHaveBeenCalledTimes(1);
      expect(clearError).toHaveBeenCalledTimes(1);
    });
  });
});
