import { Bookmark } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, TypedSelectItem } from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { USER_REASONING_EFFORT_VALUES, type UserReasoningEffort } from "@/types/api/contracts.gen";
import type { CapabilitySupport } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";

export type ReasoningEffortSelectorProps = {
  value: UserReasoningEffort | null;
  defaultValue?: UserReasoningEffort | null;
  support: CapabilitySupport | undefined;
  selectedModel: string | null;
  onChange: (value: UserReasoningEffort | null) => void;
  onSetDefault?: (value: UserReasoningEffort | null) => Promise<void>;
};

const isUserReasoningEffort = (value: string): value is UserReasoningEffort =>
  USER_REASONING_EFFORT_VALUES.some((effort) => effort === value);

const getEffortLabel = (effort: UserReasoningEffort | null, t: (key: string) => string): string => {
  switch (effort) {
    case null:
      return t("chat.models.reasoningEffort.default");
    case "none":
      return t("chat.models.reasoningEffort.none");
    case "low":
      return t("chat.models.reasoningEffort.low");
    case "medium":
      return t("chat.models.reasoningEffort.medium");
    case "high":
      return t("chat.models.reasoningEffort.high");
    case "max":
      return t("chat.models.reasoningEffort.max");
  }
};

const getEffortLevel = (effort: UserReasoningEffort | null): number => {
  switch (effort) {
    case null:
      return 0;
    case "none":
      return 0;
    case "low":
      return 1;
    case "medium":
      return 2;
    case "high":
      return 3;
    case "max":
      return 4;
  }
};

const ReasoningEffortMeter = ({ effort }: { effort: UserReasoningEffort | null }) => {
  const level = getEffortLevel(effort);
  const isUnknown = effort === null;
  const segments = [0, 1, 2, 3] as const;

  return (
    <div
      className="grid h-4 w-4 shrink-0 grid-cols-2 grid-rows-2 gap-0.5"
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

const getDefaultDescription = (defaultValue: UserReasoningEffort | null, t: TranslationFunction): string =>
  defaultValue === null
    ? t("chat.models.reasoningEffort.defaultProvider")
    : t("chat.models.reasoningEffort.defaultSaved", { effort: getEffortLabel(defaultValue, t) });

const getExplanation = (
  value: UserReasoningEffort | null,
  disabledReason: string | undefined,
  defaultDescription: string,
  selectedEffortLabel: string,
  t: TranslationFunction,
): string => {
  if (disabledReason) return disabledReason;
  if (value === null) return t("chat.models.reasoningEffort.tooltip.default", { effort: defaultDescription });
  return t("chat.models.reasoningEffort.tooltip.override", { effort: selectedEffortLabel });
};

const getSetDefaultLabel = (
  value: UserReasoningEffort | null,
  defaultValue: UserReasoningEffort | null,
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
  selectedModel,
  onChange,
  onSetDefault,
}: ReasoningEffortSelectorProps) => {
  const { t } = useTranslation();
  const [isSavingDefault, setIsSavingDefault] = useState(false);
  const isSupported = selectedModel !== null && support === "supported";
  const disabledReason = getDisabledReason(selectedModel, support, t);
  const selectedEffortLabel = getEffortLabel(value, t);
  const defaultDescription = getDefaultDescription(defaultValue, t);
  const explanation = getExplanation(value, disabledReason, defaultDescription, selectedEffortLabel, t);
  const canSetDefault = isSupported && onSetDefault !== undefined && value !== defaultValue && !isSavingDefault;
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
                  else if (isUserReasoningEffort(next)) onChange(next);
                }}
                disabled={!isSupported}
              >
                <SelectTrigger
                  id="reasoning-effort-select"
                  className="group h-8 w-fit justify-start border-0 bg-transparent px-0 pl-1 shadow-none hover:bg-transparent focus-visible:border-0 focus-visible:outline-none focus-visible:ring-0 focus-visible:ring-offset-0 [&>svg:last-child]:hidden"
                  aria-describedby={disabledReason ? "reasoning-effort-help" : undefined}
                  aria-label={t("chat.models.reasoningEffort.label")}
                >
                  <ReasoningEffortMeter effort={value ?? defaultValue} />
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
                  {USER_REASONING_EFFORT_VALUES.map((effort) => (
                    <TypedSelectItem key={effort} value={effort}>
                      {getEffortLabel(effort, t)}
                    </TypedSelectItem>
                  ))}
                </SelectContent>
              </Select>
              {disabledReason ? (
                <span id="reasoning-effort-help" className="sr-only">
                  {disabledReason}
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
