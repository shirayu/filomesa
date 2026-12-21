import { useCallback, useMemo, useState } from "react";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatParameterKey, ModelResponse } from "@/types/api/types.gen";
import type { ChatParams } from "@/types/chat";
import {
  COMPOSER_PARAMETER_KEYS,
  type ComposerParameterOrigin,
  type ComposerParameterValue,
  getRecommendedValue,
  isValidComposerParameterValue,
} from "./generationParameterTypes";

type OverrideState = { kind: "custom"; value: number };

type OverrideMap = Partial<Record<ChatParameterKey, OverrideState>>;

export type ChatGenerationParametersState = {
  /** Per-key view model for the popover: origin, effective value, support. */
  parameters: ComposerParameterValue[];
  /** Effective base ChatParams to feed the shared stream path, before workflow patch. */
  effectiveBase: ChatParams;
  setCustomValue: (key: ChatParameterKey, value: number) => void;
  resetToRecommended: (key: ChatParameterKey) => void;
  hasActiveOverride: (key: ChatParameterKey) => boolean;
  activeOverrideCount: number;
  historyMessageCount: number | null;
  setHistoryMessageCount: (count: number | null) => void;
};

/**
 * Owns session-scoped custom overrides for the composer-exposed generation parameters
 * (see COMPOSER_PARAMETER_KEYS). Recommendations and omitted fields are derived from the
 * selected model on every render; only the user's explicit custom value is retained as state, so
 * switching models never copies a recommendation into override state. Overrides persist across
 * model switches and initial chat save promotion; they are cleared when the chat composer scope
 * changes for a new conversation, another session, or a temp-chat transition.
 */
export const useChatGenerationParameters = (
  availableModels: ModelResponse[],
  selectedModel: string | null,
  sessionScopeKey: ChatBoundaryKey,
): ChatGenerationParametersState => {
  const [overrides, setOverrides] = useState<OverrideMap>({});
  const [scopeKey, setScopeKey] = useState(sessionScopeKey);
  const [historyMessageCount, setHistoryMessageCount] = useState<number | null>(null);

  if (scopeKey !== sessionScopeKey) {
    setScopeKey(sessionScopeKey);
    setOverrides({});
    setHistoryMessageCount(null);
  }

  const currentModel = useMemo(
    () => availableModels.find((model) => model.id === selectedModel),
    [availableModels, selectedModel],
  );
  const recommended = currentModel?.recommended_chat_params;

  const parameters = useMemo<ComposerParameterValue[]>(
    () =>
      COMPOSER_PARAMETER_KEYS.map((key) => {
        const override = overrides[key];
        const recommendedValue = getRecommendedValue(recommended, key);
        const origin: ComposerParameterOrigin = override?.kind === "custom" ? "custom" : "recommended";
        const value = override?.kind === "custom" ? override.value : recommendedValue;
        return { key, origin, value, recommendedValue };
      }),
    [overrides, recommended],
  );

  const effectiveBase = useMemo<ChatParams>(() => {
    const base: ChatParams = {};
    for (const param of parameters) {
      if (param.value === undefined) continue;
      base[param.key] = param.value;
    }
    return base;
  }, [parameters]);

  const setCustomValue = useCallback((key: ChatParameterKey, value: number) => {
    if (!isValidComposerParameterValue(key, value)) return;
    setOverrides((prev) => ({ ...prev, [key]: { kind: "custom", value } }));
  }, []);

  const resetToRecommended = useCallback((key: ChatParameterKey) => {
    setOverrides((prev) => {
      if (!(key in prev)) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  }, []);

  const hasActiveOverride = useCallback((key: ChatParameterKey) => key in overrides, [overrides]);
  const activeOverrideCount = Object.keys(overrides).length;
  const updateHistoryMessageCount = useCallback((count: number | null) => {
    if (count === null || (Number.isSafeInteger(count) && count >= 0)) setHistoryMessageCount(count);
  }, []);

  return {
    parameters,
    effectiveBase,
    setCustomValue,
    resetToRecommended,
    hasActiveOverride,
    activeOverrideCount,
    historyMessageCount,
    setHistoryMessageCount: updateHistoryMessageCount,
  };
};
