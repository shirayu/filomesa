import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { WorkflowDefinition } from "../automation/types";
import { hasAutoTitleOverrideCandidate } from "../services/autoTitleOverrideCandidate";
import type { TempSessionGuards } from "./useAutoChatTitleGeneration.guards";
import {
  canTriggerTempSession,
  hasInvalidDedicatedTitleModel,
  rememberPendingSavedTitleIntent,
} from "./useAutoChatTitleGeneration.guards";
import type { PendingSavedTitleIntent, SavedSessionGuards } from "./useAutoChatTitleGeneration.saved";
import { canTriggerSavedSession } from "./useAutoChatTitleGeneration.saved";

interface CandidateInput {
  conversationModel: WireModelId | null;
  messages: Message[];
  prompt: string;
  automationWorkflows?: readonly WorkflowDefinition[];
  titleGenerationMediaEnabled: boolean;
  modelCapabilities?: ModelCapabilities;
  contextMaxChars: number;
}

export const reportMissingDedicatedTitleModel = (
  enabled: boolean,
  modelId: WireModelId | null | undefined,
  reportError: (error: Error) => void,
): boolean => {
  if (!hasInvalidDedicatedTitleModel(enabled, modelId)) return false;
  reportError(new Error("A dedicated title generation model is enabled but no model is configured"));
  return true;
};

export const reportMissingTitleModelAfterConversationSelection = (
  conversationModel: WireModelId | null,
  enabled: boolean,
  modelId: WireModelId | null | undefined,
  hasOverrideCandidate: boolean,
  reportError: (error: Error) => void,
): boolean => {
  if (conversationModel === null || hasOverrideCandidate) return false;
  return reportMissingDedicatedTitleModel(enabled, modelId, reportError);
};

export const handleSavedTitleWithoutModelResult = ({
  enabled,
  modelId,
  generatedRef,
  pendingIntentRef,
  targetSessionId,
  isTempMode,
  guards,
  messages,
  reportError,
}: {
  enabled: boolean;
  modelId: WireModelId | null | undefined;
  generatedRef: { current: boolean };
  pendingIntentRef: { current: PendingSavedTitleIntent | null };
  targetSessionId?: SessionId | null;
  isTempMode: boolean;
  guards: SavedSessionGuards;
  messages: Message[];
  reportError: (error: Error) => void;
}): void => {
  generatedRef.current = false;
  if (reportMissingDedicatedTitleModel(enabled, modelId, reportError)) return;
  rememberPendingSavedTitleIntent(
    pendingIntentRef,
    targetSessionId,
    isTempMode,
    { ...guards, hasModel: false },
    messages,
  );
};

export const resolveSavedTitleOverrideEligibility = (
  input: CandidateInput & {
    targetSessionId?: SessionId | null;
    isEnabled: boolean;
    isLoading: boolean;
    hasModel: boolean;
    hasGenerated: boolean;
    hasExistingTitle: boolean;
    hasSufficientMessages: boolean;
  },
): { candidate: boolean; guards: SavedSessionGuards } => {
  const guards: SavedSessionGuards = { ...input, hasModel: true };
  const candidate = canTriggerSavedSession(guards) && hasAutoTitleOverrideCandidate(input);
  return { candidate, guards: { ...guards, hasModel: input.hasModel || candidate } };
};

export const resolveTempTitleOverrideEligibility = (
  input: CandidateInput & {
    isTempMode: boolean;
    isEnabled: boolean;
    hasModel: boolean;
    hasTempTitle: boolean;
    isProcessing: boolean;
    hasGenerated: boolean;
    hasSufficientMessages: boolean;
  },
): { candidate: boolean; guards: TempSessionGuards } => {
  const guards: TempSessionGuards = { ...input, hasModel: true };
  const candidate = canTriggerTempSession(guards) && hasAutoTitleOverrideCandidate(input);
  return { candidate, guards: { ...guards, hasModel: input.hasModel || candidate } };
};
