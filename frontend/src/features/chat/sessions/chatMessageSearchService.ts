import { CHAT_MESSAGE_SEARCH_PAGE_SIZE } from "@/constants/pagination";
import { apiClient } from "@/lib/api-client";
import type { MessageRole } from "@/types/api/contracts.gen";
import { searchAllChatMessagesApiSessionsSearchPost } from "@/types/api/sdk.gen";
import type { CrossSessionSearchChatMessagesResponse } from "@/types/api/types.gen";

export const searchAllChatMessages = async (
  query: string[],
  role?: MessageRole,
  offset = 0,
  limit = CHAT_MESSAGE_SEARCH_PAGE_SIZE,
): Promise<CrossSessionSearchChatMessagesResponse> => {
  const response = await searchAllChatMessagesApiSessionsSearchPost({
    client: apiClient,
    body: { q: query, role, offset, limit },
  });
  if (!response.data) {
    throw new Error("Cross-session search response data is undefined");
  }
  return response.data;
};
