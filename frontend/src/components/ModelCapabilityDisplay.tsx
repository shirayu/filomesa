import { Check, type LucideIcon, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import type { CapabilitySupport } from "@/types/api/types.gen";
import {
  MODEL_CAPABILITY_PRESENTATION,
  type ModelCapabilityDirection,
  type ModelCapabilityKey,
} from "@/utils/modelCapabilityPresentation";

const directionTextClassNames: Record<ModelCapabilityDirection, string> = {
  in: "text-sky-700 dark:text-sky-300",
  out: "text-violet-700 dark:text-violet-300",
  none: "text-emerald-700 dark:text-emerald-300",
};

const supportClassNames: Record<CapabilitySupport, string> = {
  supported: "",
  unsupported: "border-dashed border-border bg-muted/50 text-muted-foreground",
  unknown: "border-dashed border-border bg-muted/30 text-muted-foreground",
};

const getDetailClassName = (direction: ModelCapabilityDirection): string =>
  `border-current/20 bg-current/5 ${directionTextClassNames[direction]}`;

const supportMarks: Record<CapabilitySupport, string> = {
  supported: "",
  unsupported: "-",
  unknown: "?",
};

const SupportMark = ({ support, showSupportedMark }: { support: CapabilitySupport; showSupportedMark: boolean }) => {
  if (support === "supported" && showSupportedMark) {
    return <Check className="h-3 w-3" aria-hidden="true" />;
  }
  return supportMarks[support] ? <span aria-hidden="true">{supportMarks[support]}</span> : null;
};

const getSupportLabel = (support: CapabilitySupport, t: (key: string) => string): string => {
  switch (support) {
    case "supported":
      return t("models.details.supported");
    case "unsupported":
      return t("models.details.unsupported");
    case "unknown":
      return t("models.details.unknown");
  }
};

const getDirectionLabel = (direction: ModelCapabilityDirection, t: (key: string) => string): string =>
  direction === "in"
    ? t("chat.models.capability.direction.in")
    : direction === "out"
      ? t("chat.models.capability.direction.out")
      : t("chat.models.reasoningShort");

interface CompactModelIndicatorProps {
  icon: LucideIcon;
  label?: string;
  accessibility: {
    accessibleName: string;
    ariaLabel: string;
    title: string;
  };
  state: {
    support: CapabilitySupport;
    showSupportedMark: boolean;
    statusLabel?: string;
    active: boolean;
  };
  variant: "compact" | "option";
  supportedClassName: string;
}

const CompactModelIndicator = ({
  icon: Icon,
  label,
  accessibility,
  state,
  variant,
  supportedClassName,
}: CompactModelIndicatorProps) => (
  <span
    role="img"
    className={cn(
      "inline-flex flex-col items-center gap-0.5 text-[10px] font-medium leading-none",
      state.support === "supported"
        ? state.active
          ? supportedClassName
          : "text-muted-foreground"
        : supportClassNames[state.support],
      variant === "option" && "text-xs",
      variant === "compact" && "max-md:opacity-60",
    )}
    aria-label={accessibility.ariaLabel}
    title={accessibility.title}
  >
    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
    {label ? <span aria-hidden="true">{label}</span> : null}
    {state.statusLabel ? (
      <span aria-hidden="true">{state.statusLabel}</span>
    ) : (
      <SupportMark support={state.support} showSupportedMark={state.showSupportedMark} />
    )}
    <span className="sr-only">{accessibility.accessibleName}</span>
  </span>
);

export interface ModelCapabilityDisplayProps {
  capability: ModelCapabilityKey;
  support?: CapabilitySupport;
  t: (key: string) => string;
  variant?: "compact" | "option" | "detail";
  label?: string;
  active?: boolean;
  showSupportedMark?: boolean;
}

export const ModelCapabilityDisplay = ({
  capability,
  support = "supported",
  t,
  variant = "compact",
  label,
  active = true,
  showSupportedMark = false,
}: ModelCapabilityDisplayProps) => {
  const presentation = MODEL_CAPABILITY_PRESENTATION[capability];
  const Icon = presentation.icon;
  const capabilityLabel = label ?? t(presentation.labelKey);
  const supportLabel = getSupportLabel(support, t);
  const directionLabel = getDirectionLabel(presentation.direction, t);
  const accessibleLabel = `${capabilityLabel}: ${supportLabel}`;

  if (variant === "detail") {
    return (
      <>
        <span className="shrink-0 text-xs text-muted-foreground">{capabilityLabel}</span>
        <span
          role="img"
          className={cn(
            "inline-flex w-fit items-center gap-1 rounded border border-border px-1.5 py-0.5 text-xs font-medium",
            support === "supported" ? getDetailClassName(presentation.direction) : supportClassNames[support],
          )}
          aria-label={accessibleLabel}
          title={accessibleLabel}
        >
          <Icon className="h-3.5 w-3.5" aria-hidden="true" />
          <span aria-hidden="true">{directionLabel}</span>
          <SupportMark support={support} showSupportedMark={showSupportedMark} />
          <span>{supportLabel}</span>
        </span>
      </>
    );
  }

  return (
    <CompactModelIndicator
      icon={Icon}
      label={directionLabel}
      accessibility={{
        accessibleName: capabilityLabel,
        ariaLabel: variant === "option" ? capabilityLabel : accessibleLabel,
        title: accessibleLabel,
      }}
      state={{ support, showSupportedMark, active }}
      variant={variant}
      supportedClassName={directionTextClassNames[presentation.direction]}
    />
  );
};

export interface ModelReasoningDisplayProps {
  support?: CapabilitySupport;
  t: (key: string) => string;
  display?: {
    variant?: "compact" | "option";
    label?: string;
    showCompactLabel?: boolean;
    active?: boolean;
    showSupportedMark?: boolean;
  };
}

export const ModelReasoningDisplay = ({ support = "unknown", t, display }: ModelReasoningDisplayProps) => (
  <ModelCapabilityDisplay
    capability="reasoning"
    support={support}
    t={t}
    variant={display?.variant}
    label={display?.showCompactLabel === false ? undefined : display?.label}
    active={display?.active}
    showSupportedMark={display?.showSupportedMark}
  />
);

export interface ModelCapabilityAnyDisplayProps {
  t: (key: string) => string;
  variant?: "compact" | "option";
  active?: boolean;
}

export const ModelCapabilityAnyDisplay = ({ t, variant = "option", active = true }: ModelCapabilityAnyDisplayProps) => {
  const accessibleLabel = t("chat.models.capabilityAll");

  return (
    <CompactModelIndicator
      icon={Sparkles}
      label={t("chat.models.capabilityAnyShort")}
      accessibility={{ accessibleName: accessibleLabel, ariaLabel: accessibleLabel, title: accessibleLabel }}
      state={{ support: "supported", showSupportedMark: false, active }}
      variant={variant}
      supportedClassName="text-foreground"
    />
  );
};
