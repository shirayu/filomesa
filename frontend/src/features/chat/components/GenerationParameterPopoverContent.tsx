import { Pin, PinOff, RotateCcw } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PopoverCloseButton, PopoverContent } from "@/components/ui/popover";
import type { ChatParameterKey } from "@/types/api/types.gen";
import {
  COMPOSER_PARAMETER_STEP,
  type ComposerParameterValue,
  getComposerParameterConstraint,
  parseComposerParameterInput,
} from "../parameters/generation/generationParameterTypes";
import type { StructuredOutputSelection } from "../parameters/structuredOutput/useStructuredOutputSelection";
import { ComposerControlRow } from "./ComposerControlRow";
import { ConversationHistoryCountInput, type ConversationHistoryRange } from "./ConversationHistoryCountInput";
import { StructuredOutputSection } from "./StructuredOutputSection";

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

export type GenerationParameterPinning = {
  historyRangePinned?: boolean;
  pinnedKeys: ReadonlySet<ChatParameterKey>;
  onTogglePin: (key: ChatParameterKey) => void;
  onToggleHistoryRangePin?: () => void;
  isPinSaving: boolean;
};

export type GenerationParameterPopoverContentProps = {
  parameters: ComposerParameterValue[];
  historyRange: ConversationHistoryRange;
  /** Absent when the surrounding surface cannot start a chat generation. */
  structuredOutput?: StructuredOutputSelection;
  onSetCustomValue: (key: ChatParameterKey, value: number) => void;
  onResetToRecommended: (key: ChatParameterKey) => void;
  pinning: GenerationParameterPinning;
};

const ParameterRow = ({
  parameter,
  isPinned,
  onSetCustomValue,
  onResetToRecommended,
  onTogglePin,
  isPinSaving,
}: {
  parameter: ComposerParameterValue;
  isPinned: boolean;
  onSetCustomValue: (key: ChatParameterKey, value: number) => void;
  onResetToRecommended: (key: ChatParameterKey) => void;
  onTogglePin: (key: ChatParameterKey) => void;
  isPinSaving: boolean;
}) => {
  const { t } = useTranslation();
  const { key, origin, recommendedValue } = parameter;
  const constraint = getComposerParameterConstraint(key);
  const step = COMPOSER_PARAMETER_STEP[key];
  const displayValue = parameter.value ?? "";

  return (
    <ComposerControlRow
      data-testid={`generation-parameter-row-${key}`}
      label={
        <Label htmlFor={`generation-parameter-${key}`} className="flex items-center gap-1.5 text-sm">
          {getParameterLabel(key, t)}
        </Label>
      }
      control={
        <Input
          id={`generation-parameter-${key}`}
          type="number"
          inputMode="decimal"
          min={constraint?.min}
          max={constraint?.max}
          step={step}
          placeholder={
            key === "seed"
              ? t("chat.parameters.generation.seedRandomPlaceholder")
              : recommendedValue !== undefined
                ? String(recommendedValue)
                : undefined
          }
          value={displayValue}
          onChange={(event) => {
            const raw = event.target.value;
            if (raw === "") return;
            const parsed = parseComposerParameterInput(key, raw);
            if (parsed !== undefined) onSetCustomValue(key, parsed);
          }}
          className="h-8 w-24 shrink-0"
        />
      }
      actions={
        <>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            disabled={origin === "recommended"}
            title={t("chat.parameters.generation.resetToRecommended")}
            aria-label={t("chat.parameters.generation.resetToRecommendedFor", { name: getParameterLabel(key, t) })}
            onClick={() => onResetToRecommended(key)}
          >
            <RotateCcw className="h-4 w-4" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            disabled={isPinSaving}
            title={isPinned ? t("chat.parameters.generation.unpin") : t("chat.parameters.generation.pin")}
            aria-label={
              isPinned
                ? t("chat.parameters.generation.unpinFor", { name: getParameterLabel(key, t) })
                : t("chat.parameters.generation.pinFor", { name: getParameterLabel(key, t) })
            }
            aria-pressed={isPinned}
            onClick={() => onTogglePin(key)}
          >
            {isPinned ? <Pin className="h-4 w-4 fill-current" /> : <PinOff className="h-4 w-4" />}
          </Button>
        </>
      }
    />
  );
};

export const GenerationParameterPopoverContent = ({
  parameters,
  historyRange,
  structuredOutput,
  onSetCustomValue,
  onResetToRecommended,
  pinning: { historyRangePinned = false, pinnedKeys, onTogglePin, onToggleHistoryRangePin, isPinSaving },
}: GenerationParameterPopoverContentProps) => {
  const { t } = useTranslation();

  return (
    <PopoverContent
      className="max-h-[var(--radix-popover-content-available-height)] w-96 space-y-1 overflow-y-auto p-3"
      align="end"
    >
      <div className="flex items-center justify-between gap-3 pr-8 pb-2">
        <span className="text-sm font-medium text-foreground">{t("chat.parameters.generation.title")}</span>
      </div>
      <PopoverCloseButton closeLabel={t("common.actions.close")} />
      <div className="divide-y divide-border">
        {parameters.map((parameter) => (
          <ParameterRow
            key={parameter.key}
            parameter={parameter}
            isPinned={pinnedKeys.has(parameter.key)}
            onSetCustomValue={onSetCustomValue}
            onResetToRecommended={onResetToRecommended}
            onTogglePin={onTogglePin}
            isPinSaving={isPinSaving}
          />
        ))}
        <ComposerControlRow
          data-testid="generation-parameter-row-history-range"
          label={<Label htmlFor="generation-history-range">{t("chat.parameters.generation.historyRange")}</Label>}
          control={
            <ConversationHistoryCountInput
              range={historyRange}
              id="generation-history-range"
              className="h-8 w-24 shrink-0"
            />
          }
          actions={
            <>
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
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                disabled={isPinSaving || !onToggleHistoryRangePin}
                title={historyRangePinned ? t("chat.parameters.generation.unpin") : t("chat.parameters.generation.pin")}
                aria-label={
                  historyRangePinned
                    ? t("chat.parameters.generation.unpinFor", {
                        name: t("chat.parameters.generation.historyRange"),
                      })
                    : t("chat.parameters.generation.pinFor", {
                        name: t("chat.parameters.generation.historyRange"),
                      })
                }
                aria-pressed={historyRangePinned}
                onClick={() => onToggleHistoryRangePin?.()}
              >
                {historyRangePinned ? <Pin className="h-4 w-4 fill-current" /> : <PinOff className="h-4 w-4" />}
              </Button>
            </>
          }
        />
      </div>
      {structuredOutput ? (
        <div className="border-t border-border">
          <StructuredOutputSection selection={structuredOutput} />
        </div>
      ) : null}
    </PopoverContent>
  );
};
