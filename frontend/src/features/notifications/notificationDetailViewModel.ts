import type { ErrorDebugDetails } from "@/types/api/types.gen";
import type { OperationErrorCode } from "@/types/errors";
import type { NotificationHistoryItem } from "@/types/notifications";
import type { ActionId, ErrorId, RequestCorrelationId, SessionId } from "@/types/semantic-types.gen";

export interface NotificationDetailViewModel {
  message: string;
  code?: OperationErrorCode;
  reason?: string;
  detail?: string;
  context?: Record<string, unknown>;
  retryable?: boolean;
  errorId?: ErrorId;
  requestCorrelationId?: RequestCorrelationId;
  actionId?: ActionId;
  sessionId?: SessionId;
  timestamp?: string;
  debug?: ErrorDebugDetails;
}

const nonEmptyText = (value: string | null | undefined): string | undefined =>
  value !== undefined && value !== null && value !== "" ? value : undefined;

const nonEmptyContext = (value: Record<string, unknown> | null | undefined): Record<string, unknown> | undefined =>
  value && Object.keys(value).length > 0 ? value : undefined;

export const toNotificationDetailViewModel = (item: NotificationHistoryItem): NotificationDetailViewModel => ({
  message: item.message,
  code: item.error?.code,
  reason: nonEmptyText(item.error?.reason),
  detail: nonEmptyText(item.details?.detail),
  context: nonEmptyContext(item.details?.context),
  retryable: item.error?.retryable,
  errorId: item.error?.errorId,
  requestCorrelationId: item.error?.requestCorrelationId ?? undefined,
  actionId: item.error?.actionId ?? undefined,
  sessionId: item.error?.sessionId ?? undefined,
  timestamp: item.error?.timestamp ?? undefined,
  debug: item.error?.debug ?? undefined,
});
