import { crossTabEventService } from "@/services/crossTabEventBus";
import { type ChatSessionChangedMutation, CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import type { SessionId } from "@/types/semantic-types.gen";

export const publishChatSessionChanged = (sessionId: SessionId, mutation: ChatSessionChangedMutation): void => {
  crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED, payload: { sessionId, mutation } });
};

export const publishChatSessionDeleted = (sessionId: SessionId): void => {
  crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED, payload: { sessionId } });
};
