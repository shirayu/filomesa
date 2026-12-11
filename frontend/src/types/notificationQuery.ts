import type { ChatNotificationScope, NotificationSource } from "@/types/notifications";

export type ReasonSpecificOperationMessageOptIn = "client-coded";
export type QueryErrorNotificationPolicy = "notify" | "handled" | "silent";
export type SessionReadErrorPolicy = "depart";

export type QueryErrorNotificationMeta = Record<string, unknown> & {
  notificationPolicy?: QueryErrorNotificationPolicy;
  notificationSource?: NotificationSource;
  notificationOperationMessage?: string;
  notificationDedupeScope?: string;
  notificationReasonSpecificOperationMessage?: ReasonSpecificOperationMessageOptIn;
  sessionReadErrorPolicy?: SessionReadErrorPolicy;
  notificationScope?: ChatNotificationScope;
};

export const withQueryErrorNotificationMeta = (
  meta: QueryErrorNotificationMeta | undefined,
  notification: QueryErrorNotificationMeta,
): QueryErrorNotificationMeta => ({ ...(meta ?? {}), ...notification });
