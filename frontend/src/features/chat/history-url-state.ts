import type { ChatSessionSort } from "@/types/api/types.gen";
import { zChatSessionSort } from "@/types/api/zod.gen";

const CHAT_HISTORY_URL_KEYS = {
  page: "page",
  pageSize: "limit",
  sort: "sort",
} as const;

export const CHAT_HISTORY_PAGE_SIZE_OPTIONS = [10, 20, 50] as const;
export type ChatHistoryPageSize = (typeof CHAT_HISTORY_PAGE_SIZE_OPTIONS)[number];

export const isChatHistoryPageSize = (value: number): value is ChatHistoryPageSize =>
  CHAT_HISTORY_PAGE_SIZE_OPTIONS.some((option) => option === value);

export type ChatHistoryUrlState = {
  page: number;
  pageSize: ChatHistoryPageSize;
  sort: ChatSessionSort;
};

export const DEFAULT_CHAT_HISTORY_URL_STATE = {
  page: 0,
  pageSize: CHAT_HISTORY_PAGE_SIZE_OPTIONS[0],
  sort: "last_activity_desc",
} satisfies ChatHistoryUrlState;

const parsePage = (value: string | null): number => {
  const page = Number(value);
  return Number.isInteger(page) && page >= 1 ? page - 1 : DEFAULT_CHAT_HISTORY_URL_STATE.page;
};

const parseSort = (value: string | null): ChatSessionSort => {
  const parsed = zChatSessionSort.safeParse(value);
  return parsed.success ? parsed.data : DEFAULT_CHAT_HISTORY_URL_STATE.sort;
};

const parsePageSize = (value: string | null): ChatHistoryPageSize => {
  const pageSize = Number(value);
  return isChatHistoryPageSize(pageSize) ? pageSize : DEFAULT_CHAT_HISTORY_URL_STATE.pageSize;
};

export const parseChatHistoryUrlState = (searchParams: URLSearchParams): ChatHistoryUrlState => ({
  page: parsePage(searchParams.get(CHAT_HISTORY_URL_KEYS.page)),
  pageSize: parsePageSize(searchParams.get(CHAT_HISTORY_URL_KEYS.pageSize)),
  sort: parseSort(searchParams.get(CHAT_HISTORY_URL_KEYS.sort)),
});

export const serializeChatHistoryUrlState = (
  state: ChatHistoryUrlState,
  currentSearchParams?: URLSearchParams,
): URLSearchParams => {
  const searchParams = new URLSearchParams(currentSearchParams);
  searchParams.delete(CHAT_HISTORY_URL_KEYS.page);
  searchParams.delete(CHAT_HISTORY_URL_KEYS.pageSize);
  searchParams.delete(CHAT_HISTORY_URL_KEYS.sort);
  searchParams.delete("title");
  searchParams.delete("model");

  if (state.page > 0) searchParams.set(CHAT_HISTORY_URL_KEYS.page, String(state.page + 1));
  if (state.pageSize !== DEFAULT_CHAT_HISTORY_URL_STATE.pageSize) {
    searchParams.set(CHAT_HISTORY_URL_KEYS.pageSize, String(state.pageSize));
  }
  if (state.sort !== DEFAULT_CHAT_HISTORY_URL_STATE.sort) searchParams.set(CHAT_HISTORY_URL_KEYS.sort, state.sort);

  return searchParams;
};
