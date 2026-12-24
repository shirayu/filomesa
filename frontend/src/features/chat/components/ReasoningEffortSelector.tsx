import { Bookmark } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, TypedSelectItem } from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { ReasoningEffort } from "@/types/api/contracts.gen";
import type { CapabilitySupport } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";
import { getSelectableReasoningEfforts, isReasoningEffortSupported } from "../parameters/reasoningEffortCapabilities";

export type ReasoningEffortSelectorProps = {
  value: ReasoningEffort | null;
  defaultValue?: ReasoningEffort | null;
  support: CapabilitySupport | undefined;
  reasoningEfforts?: ReasoningEffort[] | null;
  selectedModel: string | null;
  onChange: (value: ReasoningEffort | null) => void;
  onSetDefault?: (value: ReasoningEffort | null) => Promise<void>;
};

const isReasoningEffort = (value: string, selectableEfforts: ReasoningEffort[]): value is ReasoningEffort =>
  selectableEfforts.some((effort) => effort === value);

const getEffortLabel = (effort: ReasoningEffort | null, t: (key: string) => string): string => {
  switch (effort) {
    case null:
      return t("chat.models.reasoningEffort.default");
    case "none":
      return t("chat.models.reasoningEffort.none");
    case "minimal":
      return t("chat.models.reasoningEffort.minimal");
    case "low":
      return t("chat.models.reasoningEffort.low");
    case "medium":
      return t("chat.models.reasoningEffort.medium");
    case "high":
      return t("chat.models.reasoningEffort.high");
    case "xhigh":
      return t("chat.models.reasoningEffort.xhigh");
    case "max":
      return t("chat.models.reasoningEffort.max");
  }
};

const getEffortLevel = (effort: ReasoningEffort | null): number => {
  switch (effort) {
    case null:
    case "none":
      return 0;
    case "minimal":
      return 1;
    case "low":
      return 2;
    case "medium":
      return 3;
    case "high":
      return 4;
    case "xhigh":
      return 5;
    case "max":
      return 6;
  }
};

const ReasoningEffortMeter = ({ effort }: { effort: ReasoningEffort | null }) => {
  const level = getEffortLevel(effort);
  const isUnknown = effort === null;
  const segments = [0, 1, 2, 3, 4, 5] as const;

  return (
    <div
      className="grid h-4 w-4 shrink-0 grid-cols-3 grid-rows-2 gap-0.5"
      data-testid="reasoning-effort-meter"
      aria-hidden="true"
    >
      {segments.map((segment) => (
        <span
          key={segment}
          data-testid="reasoning-effort-meter-segment"
          data-filled={segment < level}
          className={cn(
            "rounded-[1px] transition-colors",
            isUnknown
              ? "border border-muted-foreground/35 bg-muted-foreground/35"
              : segment < level
                ? "border border-primary bg-primary"
                : "border border-muted-foreground/50 bg-transparent",
          )}
        />
      ))}
    </div>
  );
};

const getDisabledReason = (
  selectedModel: string | null,
  support: CapabilitySupport | undefined,
  t: (key: string) => string,
): string | undefined => {
  if (selectedModel === null) return t("chat.models.reasoningEffort.disabled.modelUnselected");
  if (support === "unsupported") return t("chat.models.reasoningEffort.disabled.unsupported");
  if (support !== "supported") return t("chat.models.reasoningEffort.disabled.unknown");
  return undefined;
};

const getDefaultDescription = (
  defaultValue: ReasoningEffort | null,
  isDefaultSupported: boolean,
  t: TranslationFunction,
): string => {
  if (defaultValue === null) return t("chat.models.reasoningEffort.defaultProvider");
  const effortLabel = getEffortLabel(defaultValue, t);
  return isDefaultSupported
    ? t("chat.models.reasoningEffort.defaultSaved", { effort: effortLabel })
    : t("chat.models.reasoningEffort.defaultUnsupported", { effort: effortLabel });
};

const getExplanation = (
  value: ReasoningEffort | null,
  isValueSupported: boolean,
  isDefaultSupported: boolean,
  defaultValue: ReasoningEffort | null,
  disabledReason: string | undefined,
  defaultDescription: string,
  selectedEffortLabel: string,
  t: TranslationFunction,
): string => {
  if (disabledReason) return disabledReason;
  if (value === null && !isDefaultSupported) {
    return t("chat.models.reasoningEffort.tooltip.defaultUnsupported", { effort: getEffortLabel(defaultValue, t) });
  }
  if (value !== null && !isValueSupported) {
    return t("chat.models.reasoningEffort.tooltip.overrideUnsupported", { effort: selectedEffortLabel });
  }
  if (value === null) return t("chat.models.reasoningEffort.tooltip.default", { effort: defaultDescription });
  return t("chat.models.reasoningEffort.tooltip.override", { effort: selectedEffortLabel });
};

const getSetDefaultLabel = (
  value: ReasoningEffort | null,
  defaultValue: ReasoningEffort | null,
  selectedEffortLabel: string,
  t: TranslationFunction,
): string => {
  if (value === defaultValue) return t("chat.models.reasoningEffort.defaultAlreadySet");
  if (value === null) return t("chat.models.reasoningEffort.setProviderDefault");
  return t("chat.models.reasoningEffort.setDefault", { effort: selectedEffortLabel });
};

export const ReasoningEffortSelector = ({
  value,
  defaultValue = null,
  support,
  reasoningEfforts,
  selectedModel,
  onChange,
  onSetDefault,
}: ReasoningEffortSelectorProps) => {
  const { t } = useTranslation();
  const [isSavingDefault, setIsSavingDefault] = useState(false);
  const selectableEfforts = getSelectableReasoningEfforts(reasoningEfforts);
  const isSupported = selectedModel !== null && support === "supported";
  const defaultEffortSupported = isReasoningEffortSupported(defaultValue, reasoningEfforts);
  const selectedEffortSupported = isReasoningEffortSupported(value, reasoningEfforts);
  const disabledReason = getDisabledReason(selectedModel, support, t);
  const selectedEffortLabel = getEffortLabel(value, t);
  const defaultDescription = getDefaultDescription(defaultValue, defaultEffortSupported, t);
  const explanation = getExplanation(
    value,
    selectedEffortSupported,
    defaultEffortSupported,
    defaultValue,
    disabledReason,
    defaultDescription,
    selectedEffortLabel,
    t,
  );
  const accessibleDescription =
    disabledReason ??
    (value !== null && !selectedEffortSupported
      ? t("chat.models.reasoningEffort.unsupportedOption", { effort: selectedEffortLabel })
      : !defaultEffortSupported
        ? defaultDescription
        : undefined);
  const canSetDefault =
    isSupported && selectedEffortSupported && onSetDefault !== undefined && value !== defaultValue && !isSavingDefault;
  const setDefaultLabel = getSetDefaultLabel(value, defaultValue, selectedEffortLabel, t);
  const handleSetDefault = async () => {
    if (!canSetDefault || onSetDefault === undefined) return;
    setIsSavingDefault(true);
    try {
      await onSetDefault(value);
    } finally {
      setIsSavingDefault(false);
    }
  };

  return (
    <div className="flex min-w-0 items-center" data-testid="reasoning-effort-selector">
      <TooltipProvider delayDuration={0}>
        <Tooltip>
          <TooltipTrigger asChild>
            <div
              className="flex min-w-0 items-center rounded-md p-1 transition-colors hover:bg-accent/70"
              data-testid="reasoning-effort-hover-target"
            >
              <label className="sr-only" htmlFor="reasoning-effort-select">
                {t("chat.models.reasoningEffort.label")}
              </label>
              <Select
                value={value ?? "default"}
                onValueChange={(next) => {
                  if (next === "default") onChange(null);
                  else if (isReasoningEffort(next, selectableEfforts)) onChange(next);
                }}
                disabled={!isSupported}
              >
                <SelectTrigger
                  id="reasoning-effort-select"
                  className="group h-8 w-fit justify-start border-0 bg-transparent px-0 pl-1 shadow-none hover:bg-transparent focus-visible:border-0 focus-visible:outline-none focus-visible:ring-0 focus-visible:ring-offset-0 [&>svg:last-child]:hidden"
                  aria-describedby={accessibleDescription ? "reasoning-effort-help" : undefined}
                  aria-label={t("chat.models.reasoningEffort.label")}
                >
                  <ReasoningEffortMeter effort={value ?? (defaultEffortSupported ? defaultValue : null)} />
                </SelectTrigger>
                <SelectContent
                  header={
                    onSetDefault ? (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="w-full justify-start"
                        disabled={!canSetDefault}
                        onClick={() => void handleSetDefault()}
                        data-testid="reasoning-effort-set-default"
                      >
                        <Bookmark className="h-4 w-4" aria-hidden="true" />
                        {setDefaultLabel}
                      </Button>
                    ) : undefined
                  }
                >
                  <SelectItem value="default">
                    {t("chat.models.reasoningEffort.defaultOption", { effort: defaultDescription })}
                  </SelectItem>
                  {value !== null && !selectedEffortSupported ? (
                    <TypedSelectItem value={value} disabled>
                      {t("chat.models.reasoningEffort.unsupportedOption", { effort: selectedEffortLabel })}
                    </TypedSelectItem>
                  ) : null}
                  {selectableEfforts.map((effort) => (
                    <TypedSelectItem key={effort} value={effort}>
                      {getEffortLabel(effort, t)}
                    </TypedSelectItem>
                  ))}
                </SelectContent>
              </Select>
              {accessibleDescription ? (
                <span id="reasoning-effort-help" className="sr-only">
                  {accessibleDescription}
                </span>
              ) : null}
            </div>
          </TooltipTrigger>
          <TooltipContent>
            <p>{explanation}</p>
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
    </div>
  );
};
