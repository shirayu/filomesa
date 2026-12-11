import type { WorkflowDefinition } from "@/features/chat/automation/types";
import type { ChatTitleGenerationSettings, ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";

export interface AutoTitleGenerationArgs {
  messages: Message[];
  isLoading: boolean;
  setting: ChatTitleGenerationSettings;
  modelCapabilities?: ModelCapabilities;
  selectedModel: WireModelId | null;
  automationWorkflows?: readonly WorkflowDefinition[];
  isTempMode: boolean;
  tempTitle: string | null;
  setTempTitle: (title: string | null) => void;
  sessionId?: SessionId;
  sessionTitle?: string | null;
}

export interface AutoTitleGenerationResult {
  triggerSavedSession: (sessionId?: SessionId | null, messages?: Message[]) => Promise<void>;
  triggerTempSession: () => Promise<void>;
  isGenerating: boolean;
  stop: () => void;
}
