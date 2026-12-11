import type { QueryErrorNotificationMeta } from "@/types/notificationQuery";

declare module "@tanstack/react-query" {
  interface Register {
    queryMeta: QueryErrorNotificationMeta;
    mutationMeta: QueryErrorNotificationMeta;
  }
}
