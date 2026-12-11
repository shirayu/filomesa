import { RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ChatParameterKey } from "@/types/api/types.gen";
import {
  COMPOSER_PARAMETER_STEP,
  type ComposerParameterValue,
  getComposerParameterConstraint,
  parseComposerParameterInput,
} from "../parameters/generation/generationParameterTypes";
import { ConversationHistoryCountInput, type ConversationHistoryRange } from "./ConversationHistoryCountInput";

const getParameterLabel = (key: ChatParameterKey, t: (key: string) => string): string => {
  switch (key) {
    case "temperature":
      return t("chat.parameters.temperature");
    case "top_p":
      return t("chat.parameters.topP");
    case "frequency_penalty":
      return t("chat.parameters.frequencyPenalty");
    case "presence_penalty":
      return t("chat.parameters.presencePenalty");
    case "max_completion_tokens":
      return t("chat.parameters.maxCompletionTokens");
    case "seed":
      return t("chat.parameters.seed");
  }
};

export type PinnedParameterQuickControlsProps = {
  pinnedKeys: readonly ChatParameterKey[];
  parameters: ComposerParameterValue[];
  historyRangePinned?: boolean;
  historyRange?: ConversationHistoryRange;
  onSetCustomValue: (key: ChatParameterKey, value: number) => void;
  onResetToRecommended: (key: ChatParameterKey) => void;
};

/**
 * Ordered parameter controls and the optional history-range control rendered above the
 * composer's send row. Renders nothing when neither kind of control is pinned.
 * nowrap + horizontal scroll keeps mobile composer height stable instead of wrapping to a second
 * row.
 */
export const PinnedParameterQuickControls = ({
  pinnedKeys,
  parameters,
  historyRangePinned = false,
  historyRange,
  onSetCustomValue,
  onResetToRecommended,
}: PinnedParameterQuickControlsProps) => {
  const { t } = useTranslation();
  if (pinnedKeys.length === 0 && !historyRangePinned) return null;

  const byKey = new Map(parameters.map((parameter) => [parameter.key, parameter]));

  return (
    <div
      className="flex min-w-0 items-center gap-3 overflow-x-auto whitespace-nowrap pb-1"
      data-testid="pinned-parameter-quick-controls"
    >
      {pinnedKeys.map((key) => {
        const parameter = byKey.get(key);
        if (!parameter) return null;
        const constraint = getComposerParameterConstraint(key);
        const step = COMPOSER_PARAMETER_STEP[key];
        const displayValue = parameter.value ?? "";
        return (
          <div key={key} className="flex shrink-0 items-center gap-1" data-testid={`pinned-parameter-${key}`}>
            <Label htmlFor={`pinned-parameter-${key}`} className="text-xs text-muted-foreground">
              {getParameterLabel(key, t)}
            </Label>
            <Input
              id={`pinned-parameter-${key}`}
              type="number"
              inputMode="decimal"
              min={constraint?.min}
              max={constraint?.max}
              step={step}
              placeholder={key === "seed" ? t("chat.parameters.generation.seedRandomPlaceholder") : undefined}
              value={displayValue}
              onChange={(event) => {
                const raw = event.target.value;
                if (raw === "") return;
                const parsed = parseComposerParameterInput(key, raw);
                if (parsed !== undefined) onSetCustomValue(key, parsed);
              }}
              className="h-7 w-20 shrink-0 text-xs"
            />
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              disabled={parameter.origin === "recommended"}
              title={t("chat.parameters.generation.resetToRecommended")}
              aria-label={t("chat.parameters.generation.resetToRecommendedFor", { name: getParameterLabel(key, t) })}
              onClick={() => onResetToRecommended(key)}
            >
              <RotateCcw className="h-4 w-4" />
            </Button>
          </div>
        );
      })}
      {historyRangePinned && historyRange ? (
        <div className="flex shrink-0 items-center gap-1" data-testid="pinned-parameter-history-range">
          <Label htmlFor="pinned-parameter-history-range" className="text-xs text-muted-foreground">
            {t("chat.parameters.generation.historyRange")}
          </Label>
          <ConversationHistoryCountInput
            range={historyRange}
            id="pinned-parameter-history-range"
            className="h-7 w-20 shrink-0 text-xs"
          />
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            disabled={historyRange.historyMessageCount === null}
            title={t("chat.parameters.generation.resetHistoryRange")}
            aria-label={t("chat.parameters.generation.resetHistoryRange")}
            onClick={() => historyRange.onHistoryMessageCountChange(null)}
          >
            <RotateCcw className="h-4 w-4" />
          </Button>
        </div>
      ) : null}
    </div>
  );
};
