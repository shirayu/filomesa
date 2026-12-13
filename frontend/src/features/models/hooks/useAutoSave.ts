import { useEffect, useRef } from "react";
import { AUTO_SAVE_DEBOUNCE_DELAY_MS, AUTO_SAVE_STATUS_RESET_DURATION_MS } from "@/constants/ui";

export type AutoSaveStatus = "idle" | "saving" | "saved" | "error";

interface UseAutoSaveOptions<T> {
  value: T;
  lastSaved: T;
  onSave: (value: T) => Promise<void> | void;
  onStatusChange: (status: AutoSaveStatus) => void;
  onError?: (error: unknown) => void;
  delay?: number;
  enabled?: boolean;
}

export const useAutoSave = <T>({
  value,
  lastSaved,
  onSave,
  onStatusChange,
  onError,
  delay = AUTO_SAVE_DEBOUNCE_DELAY_MS,
  enabled = true,
}: UseAutoSaveOptions<T>) => {
  const saveVersionRef = useRef(0);
  const saveTimeoutRef = useRef<number | undefined>(undefined);
  const resetStatusTimeoutRef = useRef<number | undefined>(undefined);
  const pendingSaveKeyRef = useRef<string | null>(null);
  const valueRef = useRef(value);
  const onSaveRef = useRef(onSave);
  const onStatusChangeRef = useRef(onStatusChange);
  const onErrorRef = useRef(onError);
  const saveRequestRef = useRef<(value: T, saveVersion: number, notifyStatus: boolean) => void>(() => undefined);
  const serializedValue = JSON.stringify(value);
  const serializedLastSaved = JSON.stringify(lastSaved);
  const saveKey = `${serializedLastSaved}::${serializedValue}`;

  const hasChanges = serializedValue !== serializedLastSaved;

  useEffect(() => {
    valueRef.current = value;
    onSaveRef.current = onSave;
    onStatusChangeRef.current = onStatusChange;
    onErrorRef.current = onError;
  }, [value, onSave, onStatusChange, onError]);

  useEffect(() => {
    saveRequestRef.current = (nextValue: T, saveVersion: number, notifyStatus: boolean) => {
      if (notifyStatus) {
        onStatusChangeRef.current("saving");
      }
      void Promise.resolve(onSaveRef.current(nextValue))
        .then(() => {
          if (saveVersionRef.current === saveVersion) {
            pendingSaveKeyRef.current = null;
            if (notifyStatus) {
              onStatusChangeRef.current("saved");
              // lint: timer-lifecycle-exempt - cleared by the unmount cleanup of resetStatusTimeoutRef
              resetStatusTimeoutRef.current = window.setTimeout(() => {
                onStatusChangeRef.current("idle");
                resetStatusTimeoutRef.current = undefined;
              }, AUTO_SAVE_STATUS_RESET_DURATION_MS);
            }
          }
        })
        .catch((error: unknown) => {
          if (saveVersionRef.current === saveVersion) {
            pendingSaveKeyRef.current = null;
            console.error("Failed to auto-save:", error);
            if (notifyStatus) {
              onErrorRef.current?.(error);
              onStatusChangeRef.current("error");
            }
          }
        });
    };
  }, []);

  useEffect(() => {
    if (!enabled || !hasChanges) {
      if (saveTimeoutRef.current !== undefined) {
        window.clearTimeout(saveTimeoutRef.current);
        saveTimeoutRef.current = undefined;
      }
      pendingSaveKeyRef.current = null;
      return;
    }

    if (pendingSaveKeyRef.current === saveKey) {
      return;
    }

    if (saveTimeoutRef.current !== undefined) {
      window.clearTimeout(saveTimeoutRef.current);
    }

    if (resetStatusTimeoutRef.current !== undefined) {
      window.clearTimeout(resetStatusTimeoutRef.current);
      resetStatusTimeoutRef.current = undefined;
    }

    const saveVersion = ++saveVersionRef.current;
    pendingSaveKeyRef.current = saveKey;

    saveTimeoutRef.current = window.setTimeout(() => {
      saveTimeoutRef.current = undefined;
      saveRequestRef.current(valueRef.current, saveVersion, true);
    }, delay);
  }, [enabled, hasChanges, saveKey, delay]);

  useEffect(() => {
    return () => {
      if (saveTimeoutRef.current !== undefined) {
        window.clearTimeout(saveTimeoutRef.current);
        saveTimeoutRef.current = undefined;
        const saveVersion = ++saveVersionRef.current;
        saveRequestRef.current(valueRef.current, saveVersion, false);
      }
      if (resetStatusTimeoutRef.current !== undefined) {
        window.clearTimeout(resetStatusTimeoutRef.current);
      }
    };
  }, []);
};
