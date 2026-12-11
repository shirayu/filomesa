import type { KeyboardEvent } from "react";
import type { ModelSelectRow } from "./modelSelectRows";

const isTabNavigableRow = (row: ModelSelectRow): row is Exclude<ModelSelectRow, { kind: "empty" }> =>
  row.kind === "model" || row.kind === "group-header";

const getModelSelectRowElement = (rowKey: string): HTMLElement | null =>
  document.querySelector<HTMLElement>(`[data-model-select-row-key="${CSS.escape(rowKey)}"]`);

export const focusReplacementControl = (
  rows: readonly ModelSelectRow[],
  previousRows: readonly ModelSelectRow[],
  rowKey: string,
) => {
  const previousIndex = previousRows.findIndex((row) => row.key === rowKey);
  const nearestRow = rows
    .slice(Math.min(Math.max(previousIndex, 0), Math.max(rows.length - 1, 0)))
    .find((row) => row.kind === "model");
  const nextControl = nearestRow
    ? getModelSelectRowElement(nearestRow.key)?.querySelector<HTMLButtonElement>("button")
    : null;
  if (nextControl) {
    nextControl.focus();
  } else {
    document.querySelector<HTMLInputElement>('[data-testid="model-select-filter-input"]')?.focus();
  }
};

export const getVirtualizedTabNavigation = (event: KeyboardEvent<HTMLElement>, rows: readonly ModelSelectRow[]) => {
  if (event.key !== "Tab" || !(event.target instanceof HTMLElement)) return null;
  const rowElement = event.target.closest<HTMLElement>("[data-model-select-row-key]");
  const rowKey = rowElement?.dataset.modelSelectRowKey;
  if (!rowElement || !rowKey) return null;

  const controls = [...rowElement.querySelectorAll<HTMLButtonElement>("button")];
  const activeControlIndex = controls.indexOf(document.activeElement as HTMLButtonElement);
  if (activeControlIndex < 0) return null;

  const reverse = event.shiftKey;
  const canUseNativeTraversal = reverse ? activeControlIndex > 0 : activeControlIndex < controls.length - 1;
  if (canUseNativeTraversal) return null;

  const rowIndex = rows.findIndex((row) => row.key === rowKey);
  const candidateRows = reverse ? rows.slice(0, rowIndex).reverse() : rows.slice(rowIndex + 1);
  const nextRow = candidateRows.find(isTabNavigableRow);
  return nextRow ? { nextRow, reverse, rowKey } : null;
};
