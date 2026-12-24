import { useCallback, useInsertionEffect, useRef, useState } from "react";
import type { ChatParameterKey } from "@/types/api/types.gen";
import { useChatParameterPin } from "./useChatParameterPin";

export type ChatParameterPinningState = {
  pinnedKeys: readonly ChatParameterKey[];
  historyRangePinned: boolean;
  isSaving: boolean;
  togglePin: (key: ChatParameterKey) => Promise<void>;
  toggleHistoryRangePin: () => Promise<void>;
};

/**
 * Wraps useChatParameterPin with the pending/saving flag and rollback-on-failure behavior the
 * chat_parameter_view setting region shares with other chat setting mutations. On failure, the
 * saved parameter order and history pin remain displayed because the mutation never applied.
 */
export const useChatParameterPinning = (
  savedPinnedParameters: readonly ChatParameterKey[],
  onError: (error: unknown) => void,
  savedHistoryRangePinned = false,
): ChatParameterPinningState => {
  const updatePinnedParameters = useChatParameterPin();
  const [isSaving, setIsSaving] = useState(false);
  // Latest requested view, so a toggle issued before the saved snapshot refetches builds on the
  // previous toggle instead of the stale snapshot. Resynced from the saved snapshot when idle.
  const latestRef = useRef({ pinned: savedPinnedParameters, historyRangePinned: savedHistoryRangePinned });
  const pendingRef = useRef(0);
  const queueRef = useRef<Promise<void>>(Promise.resolve());

  useInsertionEffect(() => {
    if (pendingRef.current === 0) {
      latestRef.current = { pinned: savedPinnedParameters, historyRangePinned: savedHistoryRangePinned };
    }
  });

  const save = useCallback(
    (
      build: (current: { pinned: readonly ChatParameterKey[]; historyRangePinned: boolean }) => {
        pinned: readonly ChatParameterKey[];
        historyRangePinned: boolean;
      },
    ): Promise<void> => {
      pendingRef.current += 1;
      setIsSaving(true);
      const run = async () => {
        const previous = latestRef.current;
        const next = build(previous);
        latestRef.current = next;
        try {
          await updatePinnedParameters([...next.pinned], next.historyRangePinned);
        } catch (error) {
          latestRef.current = previous;
          onError(error);
        } finally {
          pendingRef.current -= 1;
          if (pendingRef.current === 0) setIsSaving(false);
        }
      };
      queueRef.current = queueRef.current.then(run);
      return queueRef.current;
    },
    [updatePinnedParameters, onError],
  );

  const togglePin = useCallback(
    (key: ChatParameterKey) =>
      save((current) => ({
        ...current,
        pinned: current.pinned.includes(key)
          ? current.pinned.filter((pinned) => pinned !== key)
          : [...current.pinned, key],
      })),
    [save],
  );

  const toggleHistoryRangePin = useCallback(
    () => save((current) => ({ ...current, historyRangePinned: !current.historyRangePinned })),
    [save],
  );

  return {
    pinnedKeys: savedPinnedParameters,
    historyRangePinned: savedHistoryRangePinned,
    isSaving,
    togglePin,
    toggleHistoryRangePin,
  };
};
