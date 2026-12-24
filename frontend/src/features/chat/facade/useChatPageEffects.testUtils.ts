import { QueryClient } from "@tanstack/react-query";
import { vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type {
  ChatMessageResponse,
  ChatSessionResponse,
  ExportFormatVersion,
  RuntimeHistorySettledResponse,
  UserSettingResponse,
} from "@/types/api/types.gen";
import { zUserSettingResponse } from "@/types/api/zod.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import type { useChatPageEffects } from "./useChatPageEffects";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

export type EffectParams = Parameters<typeof useChatPageEffects>[0];
const TEST_EXPORT_FORMAT_VERSION: ExportFormatVersion = "3.0";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export const createTestUserSetting = (overrides: unknown = {}): UserSettingResponse => {
  if (!isRecord(overrides)) {
    throw new Error("Test setting overrides must be an object");
  }

  return zUserSettingResponse.parse({
    settings: {
      display: { timezone: "localtime" },
      chat: {
        title_generation: {
          auto_title_generation_enabled: false,
          title_generation_media_enabled: false,
          title_generation_model_enabled: false,
          auto_title_generation_prompt: "Generate a title",
          auto_multiple_title_generation_prompt: "Generate titles",
          auto_multiple_title_generation_max_tokens: 200,
          title_generation_context_max_chars: 3000,
        },
        composer_text_draft_persistence_enabled: true,
        session_display: {
          session_open_scroll_position:
            USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position,
          show_generation_time: true,
          keep_generation_time_after_completion: false,
          show_session_message_count: false,
          show_session_preview: false,
        },
        export: {
          chat_export_format: "json",
          chat_export_scope: USER_SETTING_DEFAULTS.settings.chat.export.chat_export_scope,
        },
        chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
      },
      attachments: USER_SETTING_DEFAULTS.settings.attachments,
      notifications: USER_SETTING_DEFAULTS.settings.notifications,
      media_cleanup: USER_SETTING_DEFAULTS.settings.media_cleanup,
      model_runtime: USER_SETTING_DEFAULTS.settings.model_runtime,
    },
    temporary_attachment_retention_hours: 24,
    ...overrides,
  });
};

export const buildSessionResponse = (
  id: ReturnType<typeof buildSessionId>,
  overrides: Partial<ChatSessionResponse> = {},
): ChatSessionResponse => ({
  id,
  user_id: buildUserId("user-1"),
  title: null,
  created_at: "2026-02-20T00:00:00Z",
  last_activity: "2026-02-20T00:00:00Z",
  revision: buildSessionRevision(1),
  ...overrides,
});

export const buildChatHistoryResponse = (
  session: Pick<ChatSessionResponse, "id"> & Partial<Omit<ChatSessionResponse, "id">>,
  messages: readonly ChatMessageResponse[],
  runtimeOverrides: Partial<RuntimeHistorySettledResponse> = {},
): ChatHistoryResponse => {
  const revision = session.revision ?? buildSessionRevision(1);
  const { id, ...sessionOverrides } = session;
  return {
    export_info: {
      format_version: TEST_EXPORT_FORMAT_VERSION,
      exported_at: "2026-02-20T00:00:00Z",
    },
    session: buildSessionResponse(id, sessionOverrides),
    runtime_history: {
      status: "settled",
      session_id: id,
      revision,
      settlement_generation: buildSettlementGeneration(1),
      selection: { kind: "empty" },
      messages: [...messages],
      workflow_history: [],
      action_settlement: null,
      ...runtimeOverrides,
    },
    workflow_execution_history: { entries: [], next_cursor: null },
  };
};

export const createTestQueryClient = (): QueryClient => {
  const queryClient = new QueryClient({
    defaultOptions: {
      mutations: { retry: false },
      queries: { retry: false },
    },
  });
  vi.spyOn(queryClient, "getQueryData");
  vi.spyOn(queryClient, "invalidateQueries");
  vi.spyOn(queryClient, "setQueryData");
  vi.spyOn(queryClient, "refetchQueries");
  return queryClient;
};

export const createMockSaveStatusController = (
  overrides: Partial<ChatSaveStatusController> = {},
): ChatSaveStatusController => ({
  savingState: "idle",
  markSaving: vi.fn(),
  markSaved: vi.fn(),
  markUnsaved: vi.fn(),
  markError: vi.fn(),
  markOffline: vi.fn(),
  resetForBoundaryChange: vi.fn(),
  ...overrides,
});

export const buildMessage = (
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

export const createMockPendingRemotePresentation = (
  overrides: Partial<ChatPendingRemotePresentationState> = {},
): ChatPendingRemotePresentationState => ({
  pendingSnapshot: null,
  setPendingSnapshot: vi.fn(),
  clearIfConverged: vi.fn(),
  ...overrides,
});

export const createParams = (overrides: Partial<EffectParams> = {}): EffectParams => {
  const defaultMessages = [
    buildMessage("root", null, "user", "root"),
    buildMessage("child1", "root", "assistant", "old assistant"),
    buildMessage("grandchild-temp", "child1", "assistant", "new assistant"),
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
    isLoading: true,
    isTempMode: false,
    allMessages: defaultMessages,
    activeMessageId: buildMessageId("child1"),
    generationFinalizedVersion: 0,
    applyCanonicalMessage: vi.fn(),
    queryClient: createTestQueryClient(),
    navigate: vi.fn(),
    setting: createTestUserSetting(),
    triggerSavedSession: vi.fn(),
    triggerTempSession: vi.fn(),
    saveStatusController: createMockSaveStatusController(),
    dirtySaveBoundaryKeyRef: { current: null },
    hasMessageEditDraftRef: { current: false },
    registerDirtySaveRetry: vi.fn(),
    onAutoSaveError: vi.fn(),
    currentSessionId: buildSessionId("session-1"),
    selectedModel: trustedWireModelId("model-1"),
    syncWithRunningModels: vi.fn(),
    runningModels: new Set<WireModelId>(),
    error: null,
    notifyError: vi.fn(),
    setIsParametersSidebarOpen: vi.fn(),
    appendActivityLog: vi.fn<(entry: ActivityLogEntry) => void>(),
    clearActivityLogs: vi.fn(),
    clearError: vi.fn(),
    onNotification: vi.fn(),
    ...overrides,
  };
};

export const setupDomEffectTestEnv = () => {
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
};

export const teardownDomEffectTestEnv = () => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
};
