import type { QueryClient } from "@tanstack/react-query";
import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { StreamDispatchResult } from "@/features/chat/automation/streamRuntime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import type { SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import type { LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import type { ModelControlContextValue } from "@/hooks/resources/modelControlContext";
import type { ChatPromptConfig, ModelCapabilities } from "@/types/api/types.gen";
import type { ChatParams } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";

export interface UseChatFacadeOptions {
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  modelCapabilities?: ModelCapabilities;
  chatPromptConfig?: ChatPromptConfig | null;
  automationWorkflows?: readonly WorkflowDefinition[];
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  onStreamFinished?: (result: StreamDispatchResult) => void;
  onSessionSaved?: (result: SaveSessionResult) => void;
  onStopPersistedActionOutcome?: (outcome: PersistedMessageActionResult) => void;
  onSessionGone: (sessionId: SessionId) => void;
  isTempMode?: boolean;
  currentSessionId?: SessionId;
  queryClient: QueryClient;
  localStreamLifecycle?: LocalStreamLifecycle;
  runWithModelLease?: ModelControlContextValue["runWithModelLease"];
}
