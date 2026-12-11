import type { InfiniteData, QueryClient, QueryKey } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import type { ChatSessionListResponse, ChatSessionSort, UpdateChatSessionTitleResponse } from "@/types/api/types.gen";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";

export interface ChatSessionListQuery {
  limit: number;
  titleQuery?: string;
  modelId?: WireModelId;
  sort?: ChatSessionSort;
}

export interface ChatSessionPagedQuery extends ChatSessionListQuery {
  page: number;
}

export const chatSessionQueryKeys = {
  all: CACHE_KEYS.CHAT_SESSIONS,
  infinite: ({ limit, titleQuery, modelId, sort }: ChatSessionListQuery) =>
    [
      ...CACHE_KEYS.CHAT_SESSIONS,
      "infinite",
      { limit, titleQuery: titleQuery ?? null, modelId: modelId ?? null, sort: sort ?? null },
    ] as const,
  paged: ({ page, limit, titleQuery, modelId, sort }: ChatSessionPagedQuery) =>
    [
      ...CACHE_KEYS.CHAT_SESSIONS,
      "paged",
      { page, limit, titleQuery: titleQuery ?? null, modelId: modelId ?? null, sort: sort ?? null },
    ] as const,
};

export type SessionPages = InfiniteData<ChatSessionListResponse>;
export type SessionPage = ChatSessionListResponse;
export type SessionQueryData = SessionPages | SessionPage;
export type SessionQuerySnapshot = [QueryKey, SessionQueryData | undefined];

export type SessionPageUpdateContext = { kind: "infinite"; pageIndex: number } | { kind: "paged"; page: number };

export type SessionPageUpdater = (
  page: ChatSessionListResponse,
  context: SessionPageUpdateContext,
) => ChatSessionListResponse;

const isInfiniteSessionData = (data: SessionQueryData): data is SessionPages => {
  return "pages" in data && Array.isArray(data.pages);
};

const snapshotSessionQueries = (queryClient: QueryClient): SessionQuerySnapshot[] => {
  return queryClient.getQueriesData<SessionQueryData>({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
};

export const applySessionUpdate = (queryClient: QueryClient, updater: SessionPageUpdater): SessionQuerySnapshot[] => {
  const snapshots = snapshotSessionQueries(queryClient);
  snapshots.forEach(([key, data]) => {
    if (!data) {
      return;
    }
    if (isInfiniteSessionData(data)) {
      queryClient.setQueryData<SessionPages>(key, {
        ...data,
        pages: data.pages.map((page, pageIndex) => updater(page, { kind: "infinite", pageIndex })),
      });
      return;
    }
    queryClient.setQueryData<SessionPage>(key, updater(data, { kind: "paged", page: data.page }));
  });
  return snapshots;
};

export const restoreSessionQueries = (queryClient: QueryClient, snapshots?: SessionQuerySnapshot[]) => {
  snapshots?.forEach(([key, data]) => {
    queryClient.setQueryData(key, data);
  });
};

export const syncSessionMetaCache = (
  queryClient: QueryClient,
  sessionId: SessionId,
  response?: UpdateChatSessionTitleResponse,
): void => {
  if (response?.session) {
    queryClient.setQueryData(CACHE_KEYS.CHAT_SESSION_META(sessionId), response.session);
  }
  void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) });
};

export { snapshotSessionQueries };
