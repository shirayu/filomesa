import type { Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { PendingSavedTitleIntent, SavedSessionGuards } from "./useAutoChatTitleGeneration.saved";

const MIN_MESSAGES_FOR_TITLE = 2;

export const hasSufficientMessages = (messages: Message[]) =>
  messages.length >= MIN_MESSAGES_FOR_TITLE && !messages.some((message) => message.isStreaming);

export const hasInvalidDedicatedTitleModel = (enabled: boolean, modelId: WireModelId | null | undefined) =>
  enabled && !modelId;

export const rememberPendingSavedTitleIntent = (
  pendingIntentRef: { current: PendingSavedTitleIntent | null },
  targetSessionId: SessionId | null | undefined,
  isTempMode: boolean,
  guards: SavedSessionGuards,
  messages: Message[],
) => {
  if (!targetSessionId || isTempMode) return;
  if (!guards.isEnabled || guards.hasGenerated || guards.hasExistingTitle || !guards.hasSufficientMessages) return;
  if (!guards.isLoading && guards.hasModel) return;
  pendingIntentRef.current = { sessionId: targetSessionId, messages };
};

export interface TempSessionGuards {
  isTempMode: boolean;
  isEnabled: boolean;
  hasModel: boolean;
  hasTempTitle: boolean;
  isProcessing: boolean;
  hasSufficientMessages: boolean;
  hasGenerated: boolean;
}

export const canTriggerTempSession = (guards: TempSessionGuards): boolean => {
  if (!guards.isTempMode) return false;
  if (!guards.isEnabled) return false;
  if (!guards.hasModel) return false;
  if (guards.hasTempTitle) return false;
  if (guards.isProcessing) return false;
  if (!guards.hasSufficientMessages) return false;
  if (guards.hasGenerated) return false;
  return true;
};
