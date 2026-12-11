import type {
  ChatSessionResponse,
  ExportInfo,
  ListWorkflowExecutionLogsResponse,
  RuntimeHistorySettledResponse,
} from "@/types/api/types.gen";
import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade";

export type ChatHistoryResponse = {
  export_info: ExportInfo;
  session: ChatSessionResponse;
  runtime_history: RuntimeHistorySettledResponse;
  runtime_reconciliation_reason?: ReconciliationTriggerReason;
  workflow_execution_history: ListWorkflowExecutionLogsResponse;
};

/**
 * The subset of `ChatHistoryResponse` the settled-history apply pipeline actually reads (session
 * id and the runtime history payload; never export/workflow metadata). A full `ChatHistoryResponse`
 * satisfies this structurally, so query-sourced callers pass it unchanged; the reconciliation
 * facade's apply-owner path, which only ever has a raw settled payload and a session id, can build
 * this minimal shape directly instead of fabricating placeholder session/export/workflow fields.
 */
export type SettledSessionHistoryView = {
  session: Pick<ChatSessionResponse, "id">;
  runtime_history: RuntimeHistorySettledResponse;
};
