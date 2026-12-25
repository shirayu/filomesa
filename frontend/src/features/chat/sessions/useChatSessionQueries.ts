import { useQueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import type { DeleteChatSessionResponse, UpdateChatSessionTitleResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  applySessionUpdate,
  restoreSessionQueries,
  type SessionQuerySnapshot,
  syncSessionMetaCache,
} from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";
import { cancelReconciliation } from "./runtimeReconciliationFacade";

export {
  type UseChatSessionsOptions,
  type UsePagedChatSessionListOptions,
  useChatSessions,
  useInfiniteChatSessionList,
  usePagedChatSessionList,
} from "./chatSessionListQueries";

interface DeleteSessionContext {
  previousData?: SessionQuerySnapshot[];
}

export const useDeleteChatSession = () => {
  const queryClient = useQueryClient();

  return useApiMutation<DeleteChatSessionResponse | undefined, unknown, SessionId, DeleteSessionContext>({
    mutationFn: chatSessionService.deleteSession,
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onMutate: async (sessionId) => {
      cancelReconciliation(sessionId);
      await Promise.all([
        queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS }),
        queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) }),
        queryClient.cancelQueries({ queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId) }),
        queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) }),
      ]);

      const previousData = applySessionUpdate(queryClient, (page) => {
        const hasDeletedSession = page.sessions.some((session) => session.id === sessionId);
        if (!hasDeletedSession) return page;

        const totalCount = Math.max(page.total_count - 1, 0);
        const hasMore = (page.page + 1) * page.limit < totalCount;
        return {
          ...page,
          sessions: page.sessions.filter((session) => session.id !== sessionId),
          has_more: hasMore,
          next_page: hasMore ? page.page + 1 : null,
          total_count: totalCount,
        };
      });

      return { previousData };
    },
    onError: (_err, _sessionId, context) => {
      restoreSessionQueries(queryClient, context?.previousData);
      void Promise.all([
        queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(_sessionId) }),
        queryClient.invalidateQueries({ queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(_sessionId) }),
        queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSION_META(_sessionId) }),
      ]);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    },
  });
};

interface UpdateTitleVariables {
  sessionId: SessionId;
  title: string;
}

interface UpdateTitleContext {
  previousData?: SessionQuerySnapshot[];
}

export const useUpdateChatSessionTitle = () => {
  const queryClient = useQueryClient();

  return useApiMutation<UpdateChatSessionTitleResponse | undefined, unknown, UpdateTitleVariables, UpdateTitleContext>({
    mutationFn: ({ sessionId, title }) => chatSessionService.updateTitle(sessionId, title),
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onMutate: async ({ sessionId, title }) => {
      await queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });

      const previousData = applySessionUpdate(queryClient, (page) => ({
        ...page,
        sessions: page.sessions.map((session) => (session.id === sessionId ? { ...session, title } : session)),
      }));

      return { previousData };
    },
    onError: (_err, _variables, context) => {
      restoreSessionQueries(queryClient, context?.previousData);
    },
    onSettled: (data, _error, { sessionId }) => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
      syncSessionMetaCache(queryClient, sessionId, data);
    },
  });
};
