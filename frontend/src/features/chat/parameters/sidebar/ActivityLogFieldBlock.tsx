import { ChevronDown, ChevronRight } from "lucide-react";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { getCollapsedPreview, getLabelColorClass, getRowToneClass, MAX_CHARS_PER_LINE } from "./activityLogFieldStyles";
import type { WorkflowDebugField } from "./activityLogViewModel";

interface FieldHeaderProps {
  field: WorkflowDebugField;
  isMultiline: boolean;
  isExpanded: boolean;
  onToggle: () => void;
  collapseLabel: string;
}

const FieldHeader = ({ field, isMultiline, isExpanded, onToggle, collapseLabel }: FieldHeaderProps) => {
  const labelColorClass = getLabelColorClass(field);
  const traceStatusBadge = (() => {
    if (field.kind !== "trace") return null;
    const s = field.traceStatus;
    if (s === WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE)
      return (
        <span className="rounded bg-amber-100/80 px-1 py-0.5 font-mono text-xs text-amber-700 dark:bg-amber-950/50 dark:text-amber-400">
          fallback
        </span>
      );
    if (s === WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW)
      return (
        <span className="rounded bg-orange-100/80 px-1 py-0.5 font-mono text-xs text-orange-700 dark:bg-orange-950/50 dark:text-orange-400">
          stopped
        </span>
      );
    if (s === WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL)
      return (
        <span className="rounded bg-red-100/80 px-1 py-0.5 font-mono text-xs text-red-700 dark:bg-red-950/50 dark:text-red-400">
          fail
        </span>
      );
    return null;
  })();

  const inner = (
    <>
      <div className="flex min-w-0 items-center gap-1.5">
        <p className={`min-w-0 font-mono text-xs font-semibold ${labelColorClass}`}>{field.label}</p>
        {traceStatusBadge}
      </div>
      {isMultiline &&
        (isExpanded ? (
          <ChevronDown className="h-3 w-3 shrink-0 text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3 w-3 shrink-0 text-muted-foreground" />
        ))}
    </>
  );

  if (isMultiline && isExpanded) {
    return (
      <button
        type="button"
        className="mb-1 flex w-full items-start justify-between gap-2 text-left"
        onClick={onToggle}
        aria-label={collapseLabel}
        aria-expanded
      >
        {inner}
      </button>
    );
  }

  return <div className="mb-1 flex items-start justify-between gap-2">{inner}</div>;
};

export interface ActivityLogFieldBlockProps {
  field: WorkflowDebugField;
  topMarginClass: string;
  isMultiline: boolean;
  isExpanded: boolean;
  onToggle: () => void;
  collapseLabel: string;
  expandLabel: string;
}

export const ActivityLogFieldBlock = ({
  field,
  topMarginClass,
  isMultiline,
  isExpanded,
  onToggle,
  collapseLabel,
  expandLabel,
}: ActivityLogFieldBlockProps) => {
  const displayValue = isExpanded || !isMultiline ? field.value : getCollapsedPreview(field.value);
  const rowToneClass = getRowToneClass(field);
  const isCollapsed = isMultiline && !isExpanded;

  const content = (
    <>
      <FieldHeader
        field={field}
        isMultiline={isMultiline}
        isExpanded={isExpanded}
        onToggle={onToggle}
        collapseLabel={collapseLabel}
      />
      <pre className="min-w-0 whitespace-pre-wrap break-all rounded bg-background/85 p-1 text-xs leading-4">
        {displayValue}
      </pre>
    </>
  );

  if (isCollapsed) {
    return (
      <button
        type="button"
        className={`w-full rounded p-1.5 text-left ${topMarginClass} ${rowToneClass}`}
        onClick={onToggle}
        aria-label={expandLabel}
        aria-expanded={false}
      >
        {content}
      </button>
    );
  }

  return <div className={`rounded p-1.5 ${topMarginClass} ${rowToneClass}`}>{content}</div>;
};

export { MAX_CHARS_PER_LINE };
