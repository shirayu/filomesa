import type { QueryClient } from "@tanstack/react-query";
import type { CrossSessionSearchChatMessagesResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";

export interface GlobalChatSearchPort {
  searchMessages: (terms: string[], offset: number, limit: number) => Promise<CrossSessionSearchChatMessagesResponse>;
  reconcileSession: (queryClient: QueryClient, sessionId: SessionId) => Promise<void>;
}
