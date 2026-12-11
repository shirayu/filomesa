import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";

export interface SavedSessionGuards {
  targetSessionId?: SessionId | null;
  isEnabled: boolean;
  hasModel: boolean;
  isLoading: boolean;
  hasSufficientMessages: boolean;
  hasGenerated: boolean;
  hasExistingTitle: boolean;
}

export const canTriggerSavedSession = (guards: SavedSessionGuards): boolean => {
  if (!guards.targetSessionId) return false;
  if (!guards.isEnabled) return false;
  if (!guards.hasModel) return false;
  if (guards.isLoading) return false;
  if (!guards.hasSufficientMessages) return false;
  if (guards.hasGenerated) return false;
  if (guards.hasExistingTitle) return false;
  return true;
};

export interface PendingSavedTitleIntent {
  sessionId: SessionId;
  messages: Message[];
}
