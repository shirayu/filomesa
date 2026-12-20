import type { Ref } from "react";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import type { DecisionAction } from "@/features/chat/decision/useDecisionAction";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import type { ChatGenerationParametersState } from "@/features/chat/parameters/generation/useChatGenerationParameters";
import type { StructuredOutputSelection } from "@/features/chat/parameters/structuredOutput/useStructuredOutputSelection";
import type { RecoveryPresentationSnapshot } from "@/features/chat/sessions/runtimeReconciliationFacade";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import type { ReasoningEffort, UserReasoningEffort } from "@/types/api/contracts.gen";
import type { CapabilitySupport, ChatParameterKey } from "@/types/api/types.gen";
import type { Message, RenderableAttachmentPart } from "@/types/chat";
import type { ChatBoundaryKey, UserId, WorkflowId } from "@/types/semantic-types.gen";
import type { JsonObject, JsonValue, WorkflowDefinition } from "../automation/types";

export interface ChatComposerHandle {
  fillText: (text: string) => void;
}

type ChatComposerConversation = {
  messages: Message[];
  contextUsage: ContextUsageDisplay;
};

type ChatComposerAuthoring = {
  selectedRole: ChatAuthoringMode;
  isLoading: boolean;
  isPreparing?: boolean;
  isTempMode?: boolean;
  imageAttachDisabled?: boolean;
  audioAttachDisabled?: boolean;
  persistedMutationUnavailableReason?: string;
  recoveryStatus?: RecoveryPresentationSnapshot | null;
  onRoleChange: (role: ChatAuthoringMode) => void;
  reasoningEffort?: UserReasoningEffort | null;
  reasoningEffortDefault?: UserReasoningEffort | null;
  reasoningSupport?: CapabilitySupport;
  reasoningEfforts?: ReasoningEffort[] | null;
  selectedModel?: string | null;
  onReasoningEffortChange?: (value: UserReasoningEffort | null) => void;
  onReasoningEffortDefaultChange?: (value: UserReasoningEffort | null) => Promise<void>;
  generationParameters?: ChatGenerationParametersState;
  structuredOutput?: StructuredOutputSelection;
  pinnedParameterKeys?: readonly ChatParameterKey[];
  historyRangePinned?: boolean;
  isPinSaving?: boolean;
  onToggleParameterPin?: (key: ChatParameterKey) => void;
  onToggleHistoryRangePin?: () => void;
  workflowControls?: {
    workflows: readonly WorkflowDefinition[];
    selectedModel: string | null;
    overrides: Record<string, { enabled?: boolean; inputs?: JsonObject }>;
    onSetEnabled: (workflowId: WorkflowId, enabled: boolean) => void;
    onSetInput: (workflowId: WorkflowId, name: string, value: JsonValue) => void;
    onReset: (workflowId: WorkflowId) => void;
  };
};

type ChatComposerCommands = {
  onSendMessage: (
    message: string,
    attachmentParts: RenderableAttachmentPart[] | undefined,
    onAdmitted: () => void,
  ) => void;
  onCancelSendPreparation?: () => void;
  onStopMessage: () => void;
};

type ChatComposerTransfer = {
  onImport?: (file: File) => Promise<void>;
  onImportData?: (data: ImportedChatPortableDocument) => Promise<void>;
  isImporting?: boolean;
};

type ChatComposerView = {
  className?: string;
  textareaRef?: Ref<HTMLTextAreaElement>;
};

export type ChatComposerProps = {
  identity: {
    userId: UserId | null;
    chatBoundaryKey: ChatBoundaryKey;
  };
  conversation: ChatComposerConversation;
  authoring: ChatComposerAuthoring;
  commands: ChatComposerCommands;
  transfer: ChatComposerTransfer;
  view?: ChatComposerView;
  /** Present only while the session is a Decision session; its form replaces the chat input. */
  decision?: DecisionAction;
};
