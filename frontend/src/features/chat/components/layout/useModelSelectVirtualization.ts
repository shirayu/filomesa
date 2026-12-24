import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { VListHandle } from "virtua";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { focusReplacementControl, getVirtualizedTabNavigation } from "./modelSelectKeyboard";
import type { ModelSelectRow } from "./modelSelectRows";

export const useModelSelectVirtualization = (rows: ModelSelectRow[]) => {
  const rowSequenceKey = rows.map((row) => row.key).join("\u0000");
  const vListRef = useRef<VListHandle | null>(null);
  const previousRowsRef = useRef<ModelSelectRow[]>(rows);
  const focusedRowKeyRef = useRef<string | null>(null);
  const pendingFocusRef = useRef<{ rowKey: string; reverse: boolean } | null>(null);
  const firstGroupKey = rows.find((row) => row.kind === "group-header")?.groupKey ?? null;
  const [activeGroupKey, setActiveGroupKey] = useState<string | null>(() => firstGroupKey);
  useAdjustStateOnChange(rows, () => setActiveGroupKey(firstGroupKey));

  const focusPendingRow = useCallback(() => {
    const pendingFocus = pendingFocusRef.current;
    if (!pendingFocus) return;
    const row = document.querySelector<HTMLElement>(`[data-model-select-row-key="${CSS.escape(pendingFocus.rowKey)}"]`);
    if (!row) return;
    const controls = row.querySelectorAll<HTMLButtonElement>("button");
    const control = pendingFocus.reverse ? controls[controls.length - 1] : controls[0];
    if (!control) return;
    pendingFocusRef.current = null;
    control.focus();
  }, []);

  const updateActiveGroup = useCallback(
    (offset: number) => {
      const list = vListRef.current;
      const firstVisibleIndex = list ? Math.max(0, Math.min(rows.length - 1, list.findItemIndex(offset))) : 0;
      let nextActiveGroupKey: string | null = null;
      for (let index = firstVisibleIndex; index >= 0; index -= 1) {
        const row = rows[index];
        if (row?.kind === "group-header") {
          nextActiveGroupKey = row.groupKey;
          break;
        }
      }
      setActiveGroupKey(nextActiveGroupKey);
      if (pendingFocusRef.current) requestAnimationFrame(focusPendingRow);
    },
    [focusPendingRow, rows],
  );

  useLayoutEffect(() => {
    const previousRows = previousRowsRef.current;
    previousRowsRef.current = rows;

    const focusedRowKey = focusedRowKeyRef.current;
    const activeElement = document.activeElement;
    if (
      focusedRowKey &&
      !rows.some((row) => row.key === focusedRowKey) &&
      (activeElement === document.body || !activeElement?.isConnected)
    ) {
      focusReplacementControl(rows, previousRows, focusedRowKey);
    }
  }, [rows]);

  const focusRow = (row: ModelSelectRow, reverse: boolean) => {
    pendingFocusRef.current = { rowKey: row.key, reverse };
    const rowIndex = rows.findIndex((candidate) => candidate.key === row.key);
    vListRef.current?.scrollToIndex(rowIndex, { align: "nearest" });
    requestAnimationFrame(focusPendingRow);
  };

  const handleListKeyDown = (event: React.KeyboardEvent<HTMLElement>) => {
    const target = event.target;
    const rowKey =
      target instanceof HTMLElement
        ? target.closest<HTMLElement>("[data-model-select-row-key]")?.dataset.modelSelectRowKey
        : null;
    if (rowKey) focusedRowKeyRef.current = rowKey;

    const navigation = getVirtualizedTabNavigation(event, rows);
    if (!navigation) return;
    event.preventDefault();
    focusRow(navigation.nextRow, navigation.reverse);
  };

  return { activeGroupKey, handleListKeyDown, rowSequenceKey, updateActiveGroup, vListRef };
};
