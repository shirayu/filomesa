import { useState } from "react";
import { useTranslation } from "react-i18next";
import { v4 as uuidv4 } from "uuid";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { normalizeRowsValue } from "../../automation/inputValidation";
import type { JsonValue, WorkflowDefinition } from "../../automation/types";

type WorkflowRowsInput = Extract<NonNullable<WorkflowDefinition["inputs"]>[string], { type: "rows" }>;
type WorkflowRow = Record<string, JsonValue>;

export const WorkflowRowsEditor = ({
  id,
  label,
  columns,
  rows,
  onConfirm,
}: {
  id: string;
  label: string;
  columns: WorkflowRowsInput["columns"];
  rows: JsonValue[];
  onConfirm: (value: JsonValue) => void;
}) => {
  const { t } = useTranslation();
  const [values, setValues] = useState(() => rows.map(asRow));
  const [rowKeys, setRowKeys] = useState(() => values.map(() => createRowKey()));
  const normalized = normalizeRowsValue(
    values,
    columns.map((column) => column.name),
    columns,
  );

  useAdjustStateOnChange(rows, () => {
    const nextValues = rows.map(asRow);
    setValues(nextValues);
    setRowKeys(nextValues.map(() => createRowKey()));
  });

  const updateCell = (rowIndex: number, columnName: string, value: string) => {
    setValues((current) => current.map((row, index) => (index === rowIndex ? { ...row, [columnName]: value } : row)));
  };
  const addRow = () => {
    setValues((current) => [...current, blankRow(columns)]);
    setRowKeys((current) => [...current, createRowKey()]);
  };
  const removeRow = (rowIndex: number) => {
    setValues((current) => current.filter((_, index) => index !== rowIndex));
    setRowKeys((current) => current.filter((_, index) => index !== rowIndex));
  };

  return (
    <fieldset className="space-y-3">
      <legend className={SURFACE_LAYOUT.settingsField.formKey}>{label}</legend>
      {values.length === 0 ? (
        <p className="rounded-md border border-dashed border-border bg-muted/50 px-3 py-2.5 text-sm text-muted-foreground">
          {t("chat.workflowComposer.emptyRows")}
        </p>
      ) : null}
      {values.map((row, rowIndex) => (
        <div key={rowKeys[rowIndex]} className="space-y-3 rounded-lg border border-border bg-muted/50 p-3">
          {columns.map((column) => (
            <WorkflowRowCell
              key={column.name}
              id={`${id}-${rowIndex}-${column.name}`}
              column={column}
              row={row}
              rowHasValues={Object.values(row).some((item) => typeof item === "string" && item.length > 0)}
              onChange={(value) => updateCell(rowIndex, column.name, value)}
            />
          ))}
          <Button type="button" variant="ghost" size="sm" onClick={() => removeRow(rowIndex)}>
            {t("chat.workflowComposer.removeRow")}
          </Button>
        </div>
      ))}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <Button type="button" variant="ghost" size="sm" onClick={addRow}>
          {t("chat.workflowComposer.addRow")}
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!normalized.valid}
          onClick={() => onConfirm(normalized.value)}
        >
          {t("chat.workflowComposer.confirmRows")}
        </Button>
      </div>
    </fieldset>
  );
};

const asRow = (row: JsonValue): WorkflowRow =>
  row !== null && typeof row === "object" && !Array.isArray(row) ? row : {};

const blankRow = (columns: WorkflowRowsInput["columns"]): WorkflowRow =>
  Object.fromEntries(columns.map((column) => [column.name, ""]));

const createRowKey = (): string => uuidv4();

const WorkflowRowCell = ({
  id,
  column,
  row,
  rowHasValues,
  onChange,
}: {
  id: string;
  column: WorkflowRowsInput["columns"][number];
  row: WorkflowRow;
  rowHasValues: boolean;
  onChange: (value: string) => void;
}) => {
  const { t } = useTranslation();
  const cell = row[column.name];
  const value = typeof cell === "string" ? cell : "";
  const missingRequired = column.required && rowHasValues && value.length === 0;

  return (
    <label htmlFor={id} className="block space-y-1">
      <span className="text-xs font-medium">
        {column.label}
        {column.required ? " *" : ""}
      </span>
      <input
        id={id}
        className="h-9 w-full rounded-md border border-border px-3 text-sm aria-invalid:border-destructive"
        value={value}
        aria-invalid={missingRequired ? true : undefined}
        onChange={(event) => onChange(event.currentTarget.value)}
      />
      {missingRequired ? <span className="text-xs text-destructive">{t("chat.workflowComposer.required")}</span> : null}
    </label>
  );
};
