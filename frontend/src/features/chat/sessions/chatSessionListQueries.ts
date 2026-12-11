import { keepPreviousData } from "@tanstack/react-query";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { CHAT_SESSION_LIST_PAGE_SIZE } from "@/constants/pagination";
import { useApiInfiniteQuery } from "@/hooks/api/useApiInfiniteQuery";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import type {
  ChatSessionListResponse,
  ChatSessionResponse,
  ChatSessionSort,
  HttpValidationError,
} from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { WireModelId } from "@/types/semantic-types.gen";
import { type ChatSessionListQuery, chatSessionQueryKeys } from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";

const buildSessionListRequest = ({
  page,
  limit,
  titleQuery,
  modelId,
  sort,
}: ChatSessionListQuery & { page: number }) => ({
  page,
  limit,
  ...(titleQuery ? { title_query: titleQuery } : {}),
  ...(modelId ? { model_id: modelId } : {}),
  ...(sort ? { sort } : {}),
});

const fetchSessionPage = async (
  page: number,
  options: ChatSessionListQuery,
  signal?: AbortSignal,
): Promise<ChatSessionListResponse> => {
  const data = await chatSessionService.listSessions({
    ...buildSessionListRequest({ page, ...options }),
    signal,
  });
  if (!data) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.CHAT_SESSION_LIST_EMPTY_RESPONSE, undefined, {
      responsePresent: false,
    });
  }
  return data;
};

export interface UseChatSessionsOptions {
  limit?: number;
  titleQuery?: string;
  modelId?: WireModelId;
  sort?: ChatSessionSort;
}

export const useInfiniteChatSessionList = ({
  limit = CHAT_SESSION_LIST_PAGE_SIZE,
  titleQuery,
  modelId,
  sort,
}: UseChatSessionsOptions = {}) => {
  const { t } = useTranslation();

  const query = useApiInfiniteQuery<ChatSessionListResponse, HttpValidationError>({
    failurePolicy: {
      kind: "notify",
      source: "chat",
      operationMessage: t("chat.sessions.loadError"),
      dedupeScope: "chat-session-list-load",
      reasonSpecificOperationMessage: "client-coded",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: chatSessionQueryKeys.infinite({ limit, titleQuery, modelId, sort }),
    initialPageParam: 0,
    queryFn: (pageParam, signal) =>
      fetchSessionPage(typeof pageParam === "number" ? pageParam : 0, { limit, titleQuery, modelId, sort }, signal),
    getNextPageParam: (lastPage) => (lastPage.has_more ? (lastPage.next_page ?? undefined) : undefined),
  });

  const sessions = useMemo<ChatSessionResponse[]>(
    () => query.data?.pages.flatMap((page) => page.sessions) ?? [],
    [query.data],
  );
  const lastPage =
    query.data && query.data.pages.length > 0 ? query.data.pages[query.data.pages.length - 1] : undefined;
  const hasMore = Boolean(lastPage?.has_more);

  return {
    ...query,
    sessions,
    lastPage,
    hasMore,
  };
};

export const useChatSessions = useInfiniteChatSessionList;

export interface UsePagedChatSessionListOptions extends UseChatSessionsOptions {
  page?: number;
}

export const usePagedChatSessionList = ({
  page = 0,
  limit = CHAT_SESSION_LIST_PAGE_SIZE,
  titleQuery,
  modelId,
  sort,
}: UsePagedChatSessionListOptions = {}) => {
  const { t } = useTranslation();
  const query = useApiQuery<ChatSessionListResponse, HttpValidationError>({
    failurePolicy: {
      kind: "notify",
      source: "chat",
      operationMessage: t("chat.sessions.loadError"),
      dedupeScope: "chat-session-list-load",
      reasonSpecificOperationMessage: "client-coded",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: chatSessionQueryKeys.paged({ page, limit, titleQuery, modelId, sort }),
    queryFn: (signal) => fetchSessionPage(page, { limit, titleQuery, modelId, sort }, signal),
    placeholderData: keepPreviousData,
  });

  return {
    ...query,
    sessions: query.data?.sessions ?? [],
    hasMore: Boolean(query.data?.has_more),
    totalCount: query.data?.total_count ?? 0,
  };
};
