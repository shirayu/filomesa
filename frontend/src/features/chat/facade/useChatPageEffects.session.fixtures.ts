import { vi } from "vitest";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import { WORKFLOW_DEFAULTS, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../automation/types";
import type { useChatPageEffects } from "./useChatPageEffects";
import {
  createMockSaveStatusController,
  createTestQueryClient,
  createTestUserSetting,
} from "./useChatPageEffects.testUtils";

type EffectParams = Parameters<typeof useChatPageEffects>[0];

export const createSessionOpenedWorkflow = (id = "wf-1", enabled = true): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(id),
  name: `Workflow ${id}`,
  enabled,
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: WORKFLOW_DEFAULTS.ON_ERROR,
  events: [
    {
      id: `${id}-session-opened`,
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED,
      steps: [],
    },
  ],
});

export const createParams = (overrides: Partial<EffectParams> = {}): EffectParams => ({
  sessionId: buildSessionId("session-1"),
  workflows: [createSessionOpenedWorkflow("wf-1")],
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
  allMessages: [],
  activeMessageId: null,
  applyCanonicalMessage: vi.fn(),
  queryClient: createTestQueryClient(),
  navigate: vi.fn(),
  setting: createTestUserSetting(),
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
});
