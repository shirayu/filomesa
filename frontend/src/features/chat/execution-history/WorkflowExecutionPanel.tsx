import { Loader2, RefreshCw } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { VList } from "virtua";
import { Button } from "@/components/ui/button";
import type { SessionId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import { useWorkflowExecutionHistory } from "./useWorkflowExecutionHistory";
import { WorkflowExecutionItem } from "./WorkflowExecutionItem";
import { sortExecutionEntries } from "./workflowExecutionViewModel";

interface WorkflowExecutionPanelProps {
  sessionId: SessionId | null;
  isTempMode: boolean;
}

const renderPanelState = ({
  isTempMode,
  sessionId,
  isLoading,
  entriesCount,
  isError,
  errorMessage,
  t,
}: {
  isTempMode: boolean;
  sessionId: SessionId | null;
  isLoading: boolean;
  entriesCount: number;
  isError: boolean;
  errorMessage: string | null;
  t: TranslationFunction;
}) => {
  if (isTempMode || !sessionId) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
        {t("chat.parameters.workflows.execution.unsavedOnly")}
      </div>
    );
  }

  if (isLoading && entriesCount === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
        {t("chat.parameters.workflows.execution.loading")}
      </div>
    );
  }

  if (isError && entriesCount === 0) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50/40 p-4 text-xs text-red-700">
        <p>{t("chat.parameters.workflows.execution.error")}</p>
        {errorMessage ? <p className="mt-1 break-all text-[11px]">{errorMessage}</p> : null}
      </div>
    );
  }

  if (!isError && entriesCount === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
        {t("chat.parameters.workflows.execution.empty")}
      </div>
    );
  }

  return null;
};

export const WorkflowExecutionPanel = ({ sessionId, isTempMode }: WorkflowExecutionPanelProps) => {
  const { t } = useTranslation();
  const expansionScope = `${sessionId ?? "none"}:${isTempMode}`;
  const [expandedExecutionState, setExpandedExecutionState] = useState<{
    scope: string;
    ids: ReadonlySet<string>;
  }>(() => ({ scope: expansionScope, ids: new Set() }));
  const [listResetKey, setListResetKey] = useState(0);
  const { entries, isLoading, isError, error, refetch, isRefetching, fetchNextPage, isFetchingNextPage, hasNextPage } =
    useWorkflowExecutionHistory({
      sessionId,
      isTempMode,
    });
  const errorMessage = error instanceof Error ? error.message : null;

  const sortedEntries = useMemo(() => sortExecutionEntries(entries), [entries]);
  // lint: primitive-type-exempt - workflow-execution-history correlation identifier
  const handleDetailsOpenChange = useCallback(
    (executionId: string, open: boolean) => {
      setExpandedExecutionState((current) => {
        const next = new Set(current.scope === expansionScope ? current.ids : undefined);
        if (open) {
          next.add(executionId);
        } else {
          next.delete(executionId);
        }
        return { scope: expansionScope, ids: next };
      });
    },
    [expansionScope],
  );

  // lint: primitive-type-exempt - workflow-execution-history correlation identifier
  const expandedExecutionIds =
    expandedExecutionState.scope === expansionScope ? expandedExecutionState.ids : new Set<string>();

  const handleRefresh = useCallback(() => {
    setListResetKey((current) => current + 1);
    void refetch();
  }, [refetch]);

  const panelState = renderPanelState({
    isTempMode,
    sessionId,
    isLoading,
    entriesCount: sortedEntries.length,
    isError,
    errorMessage,
    t,
  });

  if (panelState) {
    return panelState;
  }

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-foreground">{t("chat.parameters.workflows.execution.title")}</h3>
          <p className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.execution.count", { count: sortedEntries.length })}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} disabled={isRefetching}>
          {isRefetching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          {t("chat.parameters.workflows.execution.refresh")}
        </Button>
      </div>

      <div className="min-h-0 min-w-0 flex-1">
        <VList
          key={`${sessionId ?? "none"}-${listResetKey}`}
          data={sortedEntries}
          className="h-full min-w-0 overflow-y-auto pr-1"
          data-testid="workflow-execution-scroll-owner"
          data-scroll-owner="workflow-execution"
        >
          {(entry) => {
            // lint: primitive-type-exempt - workflow-execution-history correlation identifier
            const executionId = entry.execution_record.execution_id;
            return (
              <div
                key={executionId}
                className="min-w-0 pb-3"
                data-testid="virtua-workflow-row"
                data-execution-id={executionId}
              >
                <WorkflowExecutionItem
                  entry={entry}
                  isDetailsOpen={expandedExecutionIds.has(executionId)}
                  onDetailsOpenChange={(open) => handleDetailsOpenChange(executionId, open)}
                />
              </div>
            );
          }}
        </VList>
      </div>

      {hasNextPage ? (
        <Button
          variant="outline"
          size="sm"
          className="shrink-0"
          onClick={() => void fetchNextPage()}
          disabled={isFetchingNextPage}
        >
          {isFetchingNextPage ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
          {t("chat.parameters.workflows.execution.loadMore")}
        </Button>
      ) : null}
    </div>
  );
};
