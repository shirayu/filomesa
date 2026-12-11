import { QueryClientContext } from "@tanstack/react-query";
import { type ReactNode, useContext, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { isSessionGoneError } from "@/hooks/api/sessionReadError";
import { NOTIFICATION_SOURCES } from "@/types/notifications";
import { useNotificationActions } from "./NotificationProvider";
import { createQueryErrorNotification, type QueryErrorNotificationMeta } from "./queryErrorNotification";

const shouldNotify = (meta: QueryErrorNotificationMeta | undefined): boolean => {
  return meta?.notificationPolicy === "notify";
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const isNotificationSource = (value: unknown): boolean =>
  typeof value === "string" && (NOTIFICATION_SOURCES as readonly string[]).includes(value);

const parseQueryErrorNotificationMeta = (value: unknown): QueryErrorNotificationMeta | undefined => {
  if (!isRecord(value)) {
    return undefined;
  }
  const {
    notificationDedupeScope,
    notificationOperationMessage,
    notificationPolicy,
    notificationReasonSpecificOperationMessage,
    notificationSource,
    notificationScope,
    sessionReadErrorPolicy,
  } = value;
  if (
    (notificationDedupeScope !== undefined && typeof notificationDedupeScope !== "string") ||
    (notificationPolicy !== undefined &&
      notificationPolicy !== "notify" &&
      notificationPolicy !== "handled" &&
      notificationPolicy !== "silent") ||
    (notificationSource !== undefined && !isNotificationSource(notificationSource)) ||
    (notificationScope !== undefined && (typeof notificationScope !== "string" || notificationScope.length === 0)) ||
    (notificationOperationMessage !== undefined && typeof notificationOperationMessage !== "string") ||
    (notificationReasonSpecificOperationMessage !== undefined &&
      notificationReasonSpecificOperationMessage !== "client-coded") ||
    (notificationPolicy === "notify" &&
      (!isNotificationSource(notificationSource) ||
        typeof notificationOperationMessage !== "string" ||
        notificationOperationMessage.trim().length === 0)) ||
    (sessionReadErrorPolicy !== undefined && sessionReadErrorPolicy !== "depart")
  ) {
    return undefined;
  }
  return value;
};

const shouldSuppressSessionGoneRead = (error: unknown, meta: QueryErrorNotificationMeta | undefined): boolean =>
  meta?.sessionReadErrorPolicy === "depart" && isSessionGoneError(error);

export const QueryErrorNotificationProvider = ({ children }: { children: ReactNode }) => {
  const queryClient = useContext(QueryClientContext);
  const { t } = useTranslation();
  const { notify } = useNotificationActions();

  useEffect(() => {
    if (!queryClient) {
      return undefined;
    }

    const unsubscribeQueries = queryClient.getQueryCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "error" || event.query.state.status !== "error") {
        return;
      }

      const meta = parseQueryErrorNotificationMeta(event.query.meta);
      if (!shouldNotify(meta)) {
        return;
      }
      if (shouldSuppressSessionGoneRead(event.action.error, meta)) {
        return;
      }

      notify(
        createQueryErrorNotification({
          kind: "query",
          error: event.action.error,
          key: event.query.queryKey,
          failureCount: event.query.state.fetchFailureCount,
          meta,
          t,
        }),
      );
    });

    const unsubscribeMutations = queryClient.getMutationCache().subscribe((event) => {
      if (event.type !== "updated" || event.action.type !== "error" || event.mutation.state.status !== "error") {
        return;
      }

      const meta = parseQueryErrorNotificationMeta(event.mutation.meta);
      if (!shouldNotify(meta)) {
        return;
      }

      notify(
        createQueryErrorNotification({
          kind: "mutation",
          error: event.action.error,
          key: event.mutation.options.mutationKey,
          failureCount: event.mutation.state.failureCount,
          meta,
          t,
        }),
      );
    });

    return () => {
      unsubscribeQueries();
      unsubscribeMutations();
    };
  }, [notify, queryClient, t]);

  return children;
};
