import type { ReactNode } from "react";
import { Trans, useTranslation } from "react-i18next";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { LLAMA_SWAP_CONFIG_DOC_URL } from "@/constants/provider-docs";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import { getUsageColor } from "@/features/chat/components/contextUsage";
import { cn } from "@/lib/utils";
import type { ContextWindowSource, InputLimitSource } from "@/types/api/types.gen";

export interface ContextUsageIndicatorProps {
  usage: ContextUsageDisplay;
  className?: string;
}

const percentageFormatter = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const formatPercentage = (value: number) => percentageFormatter.format(value);
const formatTokens = (value: number) => value.toLocaleString();

const UNKNOWN_TEXT_MIN_WIDTH = "8ch"; // "? tokens"

type NumberSlotProps = { value: string; minWidth: string };

/**
 * Right-aligned so the digits stay flush against the separator that follows; only the
 * left padding grows/shrinks as the digit count changes, keeping every surrounding
 * character (separators, parentheses) in a fixed position.
 */
const NumberSlot = ({ value, minWidth }: NumberSlotProps) => (
  <span className="inline-block text-right tabular-nums" style={{ minWidth }}>
    {value}
  </span>
);

type ProgressBarProps = {
  clampedPercentage: number;
  ariaLabel: string;
  unknown?: boolean;
  measuring?: boolean;
};

const ProgressBar = ({ clampedPercentage, ariaLabel, unknown = false, measuring = false }: ProgressBarProps) => (
  <div
    role="progressbar"
    aria-valuemin={0}
    aria-valuemax={100}
    aria-valuenow={unknown ? 0 : clampedPercentage}
    aria-label={ariaLabel}
    className={cn(
      "h-1.5 w-16 overflow-hidden rounded-full bg-muted",
      measuring && "context-usage-measuring-track animate-measuring-stripes",
    )}
  >
    <div
      data-testid="context-usage-indicator-bar"
      className={cn(
        "h-full rounded-full transition-[background-color] duration-300",
        unknown && "bg-muted-foreground/30",
        measuring && "opacity-60",
      )}
      style={{
        width: unknown ? "100%" : `${clampedPercentage}%`,
        backgroundColor: unknown ? undefined : getUsageColor(clampedPercentage),
      }}
    />
  </div>
);

type IndicatorShellProps = {
  className?: string;
  explanation: string;
  tooltipContent?: ReactNode;
  children: ReactNode;
};

/**
 * The whole indicator area is the tooltip trigger so hover works regardless of which
 * part (bar or text) the pointer lands on, including the ? placeholder states.
 * `explanation` always drives the progress bar's aria-label; `tooltipContent`, when
 * provided, replaces the plain-text tooltip body (e.g. to embed a link).
 */
const IndicatorShell = ({ className, explanation, tooltipContent, children }: IndicatorShellProps) => (
  <TooltipProvider delayDuration={0}>
    <Tooltip>
      <TooltipTrigger asChild>
        <div
          data-testid="context-usage-indicator"
          className={cn("flex min-w-0 items-center gap-2 text-xs text-muted-foreground", className)}
        >
          {children}
        </div>
      </TooltipTrigger>
      <TooltipContent>
        <p>{tooltipContent ?? explanation}</p>
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
);

/**
 * Text carries the value and source in all states; color/width alone never encode meaning,
 * and the visual bar is clamped to 100% while the text stays unclamped so overshoot is not
 * hidden. Hovering the indicator always shows the same explanation used as the bar's
 * aria-label, including in the ? (unknown/window-only) states.
 */
export const ContextUsageIndicator = ({ usage, className }: ContextUsageIndicatorProps) => {
  const { t } = useTranslation();

  const sourceText = (source: ContextWindowSource | InputLimitSource) =>
    source === "configured"
      ? t("chat.contextUsage.sourceConfigured")
      : source === "provider_reported"
        ? t("chat.contextUsage.sourceProviderReported")
        : t("chat.contextUsage.sourceLitellmCatalog");

  if (usage.status === "unknown") {
    const explanation = t("chat.contextUsage.ariaLabelUnknown");
    const tooltipContent = (
      <Trans
        i18nKey="chat.contextUsage.unknownExplanation"
        components={{
          code: <code className="rounded bg-muted px-1 py-0.5" />,
          link: (
            // biome-ignore lint/a11y/useAnchorContent: Trans injects the link text as children at runtime
            <a
              href={LLAMA_SWAP_CONFIG_DOC_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="underline"
              aria-label={t("chat.contextUsage.unknownExplanationLinkLabel")}
            />
          ),
        }}
      />
    );
    return (
      <IndicatorShell className={className} explanation={explanation} tooltipContent={tooltipContent}>
        <ProgressBar unknown clampedPercentage={0} ariaLabel={explanation} />
        <span className="truncate" style={{ minWidth: UNKNOWN_TEXT_MIN_WIDTH }}>
          {t("chat.contextUsage.unknown")}
        </span>
      </IndicatorShell>
    );
  }

  if (usage.status === "window-only") {
    const explanation = t("chat.contextUsage.ariaLabelWindowOnly", {
      window: usage.windowTokens,
      source: sourceText(usage.sourceKey),
    });
    return (
      <IndicatorShell className={className} explanation={explanation}>
        <ProgressBar unknown clampedPercentage={0} ariaLabel={explanation} />
        <span className="flex items-baseline gap-1 truncate">
          <span>?</span>
          <span> {t("chat.contextUsage.windowOnlySeparator")} </span>
          <span className="tabular-nums">{formatTokens(usage.windowTokens)}</span>
        </span>
      </IndicatorShell>
    );
  }

  if (usage.status === "known-streaming") {
    const explanation = t("chat.contextUsage.ariaLabelKnownStreaming", {
      used: usage.usedTokens,
      window: usage.windowTokens,
      percentage: formatPercentage(usage.percentage),
      source: sourceText(usage.sourceKey),
    });
    const windowText = formatTokens(usage.windowTokens);
    const clampedLowerBoundPercentage = Math.min(usage.percentage, 100);
    return (
      <IndicatorShell className={className} explanation={explanation}>
        <ProgressBar clampedPercentage={clampedLowerBoundPercentage} ariaLabel={explanation} measuring />
        <span className="flex items-baseline gap-1 truncate">
          <NumberSlot value={formatTokens(usage.usedTokens)} minWidth={`${windowText.length}ch`} />
          <span className="inline-block" style={{ minWidth: "1ch" }}>
            +
          </span>
          <span> {t("chat.contextUsage.knownSeparator")} </span>
          <span className="tabular-nums">{windowText}</span>
          <span> {t("chat.contextUsage.knownPercentagePrefix")}</span>
          <span className="tabular-nums">{formatPercentage(usage.percentage)}</span>
          <span>{t("chat.contextUsage.knownStreamingPercentageSuffix")}</span>
        </span>
      </IndicatorShell>
    );
  }

  const clampedPercentage = Math.min(usage.percentage, 100);

  if (usage.status === "known") {
    const explanation = t("chat.contextUsage.ariaLabel", {
      used: usage.usedTokens,
      window: usage.windowTokens,
      percentage: formatPercentage(usage.percentage),
      source: sourceText(usage.sourceKey),
    });
    const windowText = formatTokens(usage.windowTokens);
    return (
      <IndicatorShell className={className} explanation={explanation}>
        <ProgressBar clampedPercentage={clampedPercentage} ariaLabel={explanation} />
        <span className="flex items-baseline gap-1 truncate">
          <NumberSlot value={formatTokens(usage.usedTokens)} minWidth={`${windowText.length}ch`} />
          <span className="inline-block" style={{ minWidth: "1ch" }} aria-hidden="true" />
          <span> {t("chat.contextUsage.knownSeparator")} </span>
          <span className="tabular-nums">{windowText}</span>
          <span> {t("chat.contextUsage.knownPercentagePrefix")}</span>
          <span className="tabular-nums">{formatPercentage(usage.percentage)}</span>
          <span>{t("chat.contextUsage.knownPercentageSuffix")}</span>
        </span>
      </IndicatorShell>
    );
  }

  const explanation = t("chat.contextUsage.ariaLabelInputLimit", {
    used: usage.usedTokens,
    limit: usage.limitTokens,
    percentage: formatPercentage(usage.percentage),
    source: sourceText(usage.sourceKey),
  });
  const limitText = formatTokens(usage.limitTokens);
  return (
    <IndicatorShell className={className} explanation={explanation}>
      <ProgressBar clampedPercentage={clampedPercentage} ariaLabel={explanation} />
      <span className="flex items-baseline gap-1 truncate">
        <NumberSlot value={formatTokens(usage.usedTokens)} minWidth={`${limitText.length}ch`} />
        <span> {t("chat.contextUsage.inputLimitSeparator")} </span>
        <span className="tabular-nums">{limitText}</span>
        <span> {t("chat.contextUsage.inputLimitSuffix")} </span>
        <span>{t("chat.contextUsage.inputLimitPercentagePrefix")}</span>
        <span className="tabular-nums">{formatPercentage(usage.percentage)}</span>
        <span>{t("chat.contextUsage.inputLimitPercentageSuffix")}</span>
      </span>
    </IndicatorShell>
  );
};
