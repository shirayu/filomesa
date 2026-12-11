import type { QueryKey } from "@tanstack/react-query";
import { useQueryClient } from "@tanstack/react-query";
import { shouldRetryApiError } from "@/hooks/api/apiError";
import { type AuthRecoveryPolicy, recoverAuthThenRetry } from "@/hooks/api/authRecovery";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import { useChatNotificationScope } from "@/hooks/useNotifications";
import { exponentialBackoffRetryDelay } from "@/lib/query-client";
import type { QueryErrorNotificationMeta, ReasonSpecificOperationMessageOptIn } from "@/types/notificationQuery";
import { withQueryErrorNotificationMeta } from "@/types/notificationQuery";
import type { NotificationSource } from "@/types/notifications";

export type ApiQueryFailurePolicy =
  | {
      kind: "notify";
      source: NotificationSource;
      operationMessage: string;
      dedupeScope?: string;
      reasonSpecificOperationMessage?: ReasonSpecificOperationMessageOptIn;
    }
  | { kind: "handled" }
  | { kind: "silent" };

export const buildQueryFailureMeta = (
  meta: QueryErrorNotificationMeta | undefined,
  failurePolicy: ApiQueryFailurePolicy,
  notificationScope?: QueryErrorNotificationMeta["notificationScope"],
): QueryErrorNotificationMeta =>
  withQueryErrorNotificationMeta(
    meta,
    failurePolicy.kind === "notify"
      ? {
          notificationPolicy: "notify",
          notificationSource: failurePolicy.source,
          notificationOperationMessage: failurePolicy.operationMessage,
          notificationDedupeScope: failurePolicy.dedupeScope,
          notificationReasonSpecificOperationMessage: failurePolicy.reasonSpecificOperationMessage,
          ...(notificationScope ? { notificationScope } : {}),
        }
      : { notificationPolicy: failurePolicy.kind },
  );

export const useApiQueryRuntime = () => {
  const queryClient = useQueryClient();
  const authRecoveryService = useAuthRecoveryService();
  const notificationScope = useChatNotificationScope();

  return {
    notificationScope,
    execute: <TData>(
      queryFn: (signal: AbortSignal) => Promise<TData>,
      signal: AbortSignal,
      queryKey: QueryKey,
      authRecoveryPolicy: AuthRecoveryPolicy<TData>,
    ): Promise<TData> =>
      recoverAuthThenRetry(authRecoveryService, queryClient, () => queryFn(signal), authRecoveryPolicy, queryKey),
    defaultRetry: (failureCount: number, error: unknown): boolean => shouldRetryApiError(error) && failureCount < 1,
    retryDelay: exponentialBackoffRetryDelay,
  };
};
