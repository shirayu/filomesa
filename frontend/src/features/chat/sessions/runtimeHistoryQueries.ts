import type { PersistedMessageActionResult } from "@/features/chat/hooks/useChatPersistedActionOutcome";
import { runtimeHistorySettlementToPersistedActionResult } from "@/features/chat/hooks/useChatStopPersistedActionOutcome";
import { apiClient } from "@/lib/api-client";
import type { RuntimeTerminalHandoff } from "@/types/api/contracts.gen";
import {
  exportChatSessionApiSessionsSessionIdExportGet,
  exportChatSessionsZipApiSessionsExportZipPost,
  exportChatSessionZipApiSessionsSessionIdExportZipGet,
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet,
} from "@/types/api/sdk.gen";
import type { ChatExportFormat, ChatPortableDocument, ExportFormatVersion } from "@/types/api/types.gen";
import type { MessageId, SessionId, WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import type { WorkflowExecutionStatus } from "@/types/workflow/contracts.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import { requestRuntimeHistoryApply } from "./runtimeHistoryApplyOwner";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade";
import { runReconciliationTriggerRequest } from "./runtimeReconciliationFacade.request";

const RUNTIME_HISTORY_QUERY_EXPORT_FORMAT_VERSION: ExportFormatVersion = "5.0";
const PORTABLE_EXPORT_PAGE_LIMIT = 100;

const assertPortableExportPageConsistency = (page: ChatPortableDocument, firstPage: ChatPortableDocument): void => {
  if (page.session.id !== firstPage.session.id || page.session.revision !== firstPage.session.revision) {
    throw new Error("Portable chat export changed during retrieval");
  }
};

const appendPortableExportPage = (
  messages: ChatPortableDocument["messages"],
  seenMessageIds: Set<ChatPortableDocument["messages"][number]["id"]>,
  page: ChatPortableDocument,
): void => {
  for (const message of page.messages) {
    if (seenMessageIds.has(message.id)) {
      throw new Error(`Portable chat export returned duplicate message ID: ${message.id}`);
    }
    seenMessageIds.add(message.id);
    messages.push(message);
  }
};

export interface ChatHistoryQueryOptions {
  signal?: AbortSignal;
  workflowExecutionCursor?: string;
  workflowExecutionLimit?: number;
  workflowExecutionStatus?: WorkflowExecutionStatus;
  workflowId?: WorkflowId;
  workflowExecutionRunId?: WorkflowRunId;
  /** Why this fetch is happening; forwarded to the facade's reconciliation episode. Defaults to "route". */
  reconciliationTriggerReason?: ReconciliationTriggerReason;
  onPersistedActionOutcome?: (outcome: PersistedMessageActionResult) => void;
}

class RuntimeHistoryTerminalHandoffError extends Error {
  constructor(
    public readonly handoff: RuntimeTerminalHandoff,
    cause?: unknown,
  ) {
    super(`Runtime history reconciliation handed off: ${handoff.kind}`);
    this.name = "RuntimeHistoryTerminalHandoffError";
    this.cause = cause;
  }
}

/**
 * Wires this one query caller's own `AbortSignal` to a request-local caller lease on the facade
 * episode: aborting this query releases only this caller's participation (primary, timer-wake, or
 * deferred, whichever role the facade assigned this request), never the session-wide
 * `cancelReconciliation`. The abort listener is removed as soon as the request settles so a query
 * that already has its outcome cannot later cancel a different, later episode it is no longer part
 * of (a new trigger reusing the same signal, or `signal.aborted` firing after settlement).
 */
const resolveRuntimeHistoryOutcome = (
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  signal?: AbortSignal,
): Promise<ReconciliationOutcome> => {
  const request = runReconciliationTriggerRequest(sessionId, reason, {
    apply: (payload, context) => requestRuntimeHistoryApply(sessionId, payload, context),
  });
  if (!signal) return request.outcome;
  const onAbort = (): void => request.cancel();
  if (signal.aborted) {
    request.cancel();
  } else {
    signal.addEventListener("abort", onAbort);
  }
  return request.outcome.finally(() => signal.removeEventListener("abort", onAbort));
};

const notifyPersistedActionOutcome = (
  callback: ((outcome: PersistedMessageActionResult) => void) | undefined,
  outcome: PersistedMessageActionResult,
): void => {
  if (!callback) return;
  try {
    callback(outcome);
  } catch (error) {
    console.error("Chat reconciliation callback failed", error);
  }
};

const reconciliationOutcomeToPersistedActionResult = (outcome: ReconciliationOutcome): PersistedMessageActionResult => {
  if (outcome.kind === "settled") return runtimeHistorySettlementToPersistedActionResult(outcome.payload);
  if (outcome.kind === "owner-cancelled") return { status: "aborted" };
  return { status: "failed", error: outcome.kind === "terminal-handoff" ? outcome.cause : outcome };
};

export const getRuntimeBackedChatHistory = async (
  sessionId: SessionId,
  options?: ChatHistoryQueryOptions,
): Promise<ChatHistoryResponse | undefined> => {
  let outcomeNotified = false;
  const notify = (outcome: PersistedMessageActionResult): void => {
    if (outcomeNotified) return;
    outcomeNotified = true;
    notifyPersistedActionOutcome(options?.onPersistedActionOutcome, outcome);
  };

  try {
    const [runtimeOutcome, metadataResponse, workflowResponse] = await Promise.all([
      resolveRuntimeHistoryOutcome(sessionId, options?.reconciliationTriggerReason ?? "route", options?.signal),
      getChatSessionMetadataApiSessionsSessionIdMetadataGet({
        client: apiClient,
        path: { session_id: sessionId },
        signal: options?.signal,
      }),
      listWorkflowExecutionLogsApiWorkflowsExecutionsGet({
        client: apiClient,
        query: {
          cursor: options?.workflowExecutionCursor,
          limit: options?.workflowExecutionLimit,
          status: options?.workflowExecutionStatus,
          workflow_id: options?.workflowId,
          run_id: options?.workflowExecutionRunId,
          session_id: sessionId,
        },
        signal: options?.signal,
      }),
    ]);
    if (runtimeOutcome.kind === "duplicate-upgrade-required") {
      notify(reconciliationOutcomeToPersistedActionResult(runtimeOutcome));
      return undefined;
    }
    if (runtimeOutcome.kind === "terminal-handoff") {
      notify(reconciliationOutcomeToPersistedActionResult(runtimeOutcome));
      throw new RuntimeHistoryTerminalHandoffError(runtimeOutcome.handoff, runtimeOutcome.cause);
    }
    if (runtimeOutcome.kind === "owner-cancelled") {
      notify(reconciliationOutcomeToPersistedActionResult(runtimeOutcome));
      return undefined;
    }
    if (!metadataResponse.data) {
      notify({ status: "failed" });
      return undefined;
    }
    notify(reconciliationOutcomeToPersistedActionResult(runtimeOutcome));
    return {
      export_info: {
        format_version: RUNTIME_HISTORY_QUERY_EXPORT_FORMAT_VERSION,
        exported_at: new Date().toISOString(),
      },
      session: { ...metadataResponse.data, revision: runtimeOutcome.payload.revision },
      runtime_history: runtimeOutcome.payload,
      runtime_reconciliation_reason: options?.reconciliationTriggerReason ?? "route",
      workflow_execution_history: workflowResponse.data ?? { entries: [], next_cursor: null },
    };
  } catch (error) {
    if (options?.signal?.aborted) {
      notify({ status: "aborted" });
      throw error;
    }
    notify({ status: "failed", error });
    throw error;
  }
};

export const exportPortableChatDocument = async (sessionId: SessionId): Promise<ChatPortableDocument> => {
  let offset = 0;
  let firstPage: ChatPortableDocument | undefined;
  const messages: ChatPortableDocument["messages"] = [];
  const seenMessageIds = new Set<ChatPortableDocument["messages"][number]["id"]>();

  while (true) {
    const response = await exportChatSessionApiSessionsSessionIdExportGet({
      client: apiClient,
      path: { session_id: sessionId },
      query: {
        offset,
        limit: PORTABLE_EXPORT_PAGE_LIMIT,
        order: "asc",
      },
    });
    const page = response.data;
    if (!page) {
      throw new Error("Portable chat export returned no document");
    }
    if (!firstPage) {
      firstPage = page;
      if (page.messages.length === 0) {
        throw new Error("Portable chat export returned no messages");
      }
    } else {
      assertPortableExportPageConsistency(page, firstPage);
    }
    appendPortableExportPage(messages, seenMessageIds, page);

    if (page.messages.length < PORTABLE_EXPORT_PAGE_LIMIT) {
      break;
    }
    const nextOffset = offset + page.messages.length;
    if (nextOffset <= offset) {
      throw new Error("Portable chat export pagination did not progress");
    }
    offset = nextOffset;
  }

  if (!firstPage) {
    throw new Error("Portable chat export returned no document");
  }
  return { ...firstPage, messages };
};

export const exportChatSessionToml = async (
  sessionId: SessionId,
  activeMessageId: MessageId | null = null,
): Promise<string> => {
  const response = await exportChatSessionApiSessionsSessionIdExportGet({
    client: apiClient,
    path: { session_id: sessionId },
    query: { format: "toml", ...(activeMessageId ? { active_message_id: activeMessageId } : {}) },
    parseAs: "text",
  });
  const data: unknown = response.data;
  if (typeof data !== "string") {
    throw new Error("Portable chat TOML export returned no document");
  }
  return data;
};

export interface ChatSessionZipExport {
  blob: Blob;
  skippedMediaCount: number;
}

export const exportChatSessionZip = async (
  sessionId: SessionId,
  format: ChatExportFormat,
  activeMessageId: MessageId | null = null,
): Promise<ChatSessionZipExport> => {
  const response = await exportChatSessionZipApiSessionsSessionIdExportZipGet({
    client: apiClient,
    path: { session_id: sessionId },
    query: { format, ...(activeMessageId ? { active_message_id: activeMessageId } : {}) },
    parseAs: "blob",
  });
  const data: unknown = response.data;
  if (!(data instanceof Blob)) {
    throw new Error("Chat ZIP export returned no document");
  }
  const rawSkippedMediaCount = response.response?.headers.get("X-Chat-Export-Skipped-Media-Count");
  const skippedMediaCount = rawSkippedMediaCount === null ? 0 : Number(rawSkippedMediaCount);
  if (!Number.isInteger(skippedMediaCount) || skippedMediaCount < 0) {
    throw new Error("Chat ZIP export returned an invalid skipped media count");
  }
  return { blob: data, skippedMediaCount };
};

export const exportChatSessionsZip = async (
  sessionIds: SessionId[],
  format: ChatExportFormat = "json",
): Promise<ChatSessionZipExport> => {
  const response = await exportChatSessionsZipApiSessionsExportZipPost({
    client: apiClient,
    body: { session_ids: sessionIds },
    query: { format },
    parseAs: "blob",
  });
  const data: unknown = response.data;
  if (!(data instanceof Blob)) {
    throw new Error("Chat sessions ZIP export returned no document");
  }
  const rawSkippedMediaCount = response.response?.headers.get("X-Chat-Export-Skipped-Media-Count");
  const skippedMediaCount = rawSkippedMediaCount === null ? 0 : Number(rawSkippedMediaCount);
  if (!Number.isInteger(skippedMediaCount) || skippedMediaCount < 0) {
    throw new Error("Chat sessions ZIP export returned an invalid skipped media count");
  }
  return { blob: data, skippedMediaCount };
};
