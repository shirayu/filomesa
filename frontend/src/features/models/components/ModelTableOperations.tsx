import type { ReactNode } from "react";
import { SECTION_HEADING } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { MODEL_TABLE_LAYOUT } from "./model-layout-tokens";

type TableOperationAction = {
  label: string;
  icon?: ReactNode;
  disabled?: boolean;
  onClick: () => void;
};

type TableOperationSwitch = {
  label: string;
  checked: boolean;
  disabled?: boolean;
  onCheckedChange: (checked: boolean) => void;
};

type ModelTableOperationsHeaderProps = {
  title: string;
  description?: string;
  resultSummary: string;
  primaryAction?: TableOperationAction;
  primarySwitch?: TableOperationSwitch;
  controlsClassName?: string;
  children: ReactNode;
};

export const ModelTableOperationsHeader = ({
  title,
  description,
  resultSummary,
  primaryAction,
  primarySwitch,
  controlsClassName,
  children,
}: ModelTableOperationsHeaderProps) => (
  <div className="space-y-4 border-b border-border p-4">
    <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
      <div className="min-w-0 space-y-1">
        <h2 className={SECTION_HEADING.h3.text}>{title}</h2>
        {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
        <p className="text-sm text-muted-foreground">{resultSummary}</p>
      </div>
      {primarySwitch || primaryAction ? (
        <div className="flex flex-wrap items-center gap-3">
          {primaryAction ? (
            <Button type="button" variant="outline" onClick={primaryAction.onClick} disabled={primaryAction.disabled}>
              {primaryAction.icon}
              {primaryAction.label}
            </Button>
          ) : null}
          {primarySwitch ? (
            <div className="flex items-center gap-2 text-sm font-medium">
              <span aria-hidden="true">{primarySwitch.label}</span>
              <Switch
                aria-label={primarySwitch.label}
                checked={primarySwitch.checked}
                disabled={primarySwitch.disabled}
                onCheckedChange={primarySwitch.onCheckedChange}
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
    <div className={cn("grid gap-3", controlsClassName ?? "lg:grid-cols-[2fr_repeat(3,minmax(130px,1fr))]")}>
      {children}
    </div>
  </div>
);

type ModelTableSelectionActionBarProps = {
  modeLabel: string;
  selectedCountLabel: string;
  className?: string;
  children: ReactNode;
};

export const ModelTableSelectionActionBar = ({
  modeLabel,
  selectedCountLabel,
  className,
  children,
}: ModelTableSelectionActionBarProps) => (
  <div className={cn(MODEL_TABLE_LAYOUT.selectionActionBar, className)}>
    <div className="min-w-0 space-y-1">
      <p className="text-sm font-semibold">{modeLabel}</p>
      <p className="text-sm text-muted-foreground">{selectedCountLabel}</p>
    </div>
    <div className="grid gap-2 sm:grid-cols-[220px_auto_auto]">{children}</div>
  </div>
);
