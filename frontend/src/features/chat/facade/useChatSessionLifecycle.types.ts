import type { RefObject } from "react";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import type { ChatBoundaryKey, MessageId } from "@/types/semantic-types.gen";
import type { PendingRemotePresentationApplyResult } from "./remotePresentationApply";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";
import type { SessionControls } from "./useChatSessionLifecycle.controls";
import type { ChatSessionPresentationStatus } from "./useChatSessionLifecycle.presentationStatus";

export interface UseChatSessionLifecycleResult {
  controls: SessionControls;
  saveTempChat: () => Promise<TempChatSaveResult>;
  isSavingTempChat: boolean;
  pendingActiveMessageIdAfterDeleteRef: RefObject<MessageId | null | undefined>;
  retryDirtySave: () => void;
  dirtySaveBoundaryKeyRef: RefObject<ChatBoundaryKey | null>;
  pendingRemotePresentation: ChatPendingRemotePresentationState;
  applyPendingRemoteChange: () => Promise<PendingRemotePresentationApplyResult>;
  presentationStatus: ChatSessionPresentationStatus;
  autoTitleGeneration: { isGenerating: boolean; stop: () => void };
}
