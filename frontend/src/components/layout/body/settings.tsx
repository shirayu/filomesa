import { createContext, type ReactNode, useContext } from "react";
import { useTranslation } from "react-i18next";
import type { VisualCategory } from "@/constants/visual-categories";
import { cn } from "@/lib/utils";
import { SETTING_APPLY_STATE, type SettingApplyState } from "@/types/api/contracts.gen";
import { SURFACE_LAYOUT } from "../layout-tokens";
import { InlineNotice } from "./notices";
import { PageSection } from "./panels";

const SectionCategoryContext = createContext<VisualCategory | undefined>(undefined);

type SettingsGroupProps = {
  title: string;
  description?: string;
  category?: VisualCategory;
  children: ReactNode;
  className?: string;
  headingLevel?: "h2" | "h3";
};

type SettingsSectionProps = Omit<SettingsGroupProps, "headingLevel" | "category"> & {
  category: VisualCategory;
};

export function SettingsSection({ title, description, category, children, className }: SettingsSectionProps) {
  return (
    <SectionCategoryContext.Provider value={category}>
      <PageSection header={{ title, description, category }} className={className} contentClassName="space-y-5">
        {children}
      </PageSection>
    </SectionCategoryContext.Provider>
  );
}

export function SettingsGroup({
  title,
  description,
  category,
  children,
  className,
  headingLevel = "h2",
}: SettingsGroupProps) {
  const inheritedCategory = useContext(SectionCategoryContext);
  const resolvedCategory = category ?? inheritedCategory;
  return (
    <PageSection header={{ title, description, headingLevel, category: resolvedCategory }} className={className}>
      {children}
    </PageSection>
  );
}

type SettingsFieldFeedback = {
  error?: ReactNode;
  help?: ReactNode;
};

/** Why a settings row legitimately has no shipped default to compare against. */
export type SettingsNoDefaultReason =
  /** The shown value is computed from other state or policy, not stored as its own setting. */
  | "derived"
  /** The control triggers an action instead of editing a stored value. */
  | "action"
  /** The control edits a list or composite value that owns its own reset affordance. */
  | "composite"
  /** The row is a bootstrap input that has no shipped contract default. */
  | "bootstrap";

/**
 * Every settings row declares how its shipped default is surfaced, so a row cannot silently omit it.
 * `shown` carries a default-value hint rendered beside the control; `none` records why there is none.
 */
export type SettingsDefaultHint =
  | { kind: "shown"; hint: ReactNode }
  | { kind: "none"; reason: SettingsNoDefaultReason };

export const settingsDefaultShown = (hint: ReactNode): SettingsDefaultHint => ({ kind: "shown", hint });

export const settingsDefaultNone = (reason: SettingsNoDefaultReason): SettingsDefaultHint => ({ kind: "none", reason });

type SettingsFormRowProps = {
  control: ReactNode;
  dirty?: boolean;
  feedback?: SettingsFieldFeedback;
  defaultHint: SettingsDefaultHint;
  label: ReactNode;
  className?: string;
  layout?: { labelAlign?: "start" | "center"; variant?: "form" | "inline" };
};

export const settingsDirtyFieldClassName = (isDirty: boolean, className?: string) =>
  cn(isDirty && "border-destructive bg-destructive/5 ring-1 ring-destructive/30", className);

export const settingsDirtyLabelClassName = (isDirty: boolean, className?: string) =>
  cn(isDirty && "text-destructive", className);

export const settingsDirtyControlData = (isDirty: boolean) => ({
  "data-dirty": isDirty ? "true" : undefined,
});

export function SettingsFormRow({
  control,
  dirty = false,
  feedback,
  defaultHint,
  label,
  className,
  layout,
}: SettingsFormRowProps) {
  const { labelAlign = "start", variant = "form" } = layout ?? {};
  const { error, help } = feedback ?? {};
  const aside = defaultHint.kind === "shown" ? defaultHint.hint : null;

  if (variant === "inline") {
    return (
      <div
        className={settingsDirtyFieldClassName(dirty, cn(SURFACE_LAYOUT.settingsField.row, "space-y-2", className))}
        {...settingsDirtyControlData(dirty)}
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {control}
          <div className={settingsDirtyLabelClassName(dirty, cn(SURFACE_LAYOUT.settingsField.formKey, "min-w-0"))}>
            {label}
          </div>
          {aside}
        </div>
        {error ? (
          <div className={SURFACE_LAYOUT.settingsField.error} role="alert">
            {error}
          </div>
        ) : null}
        {help ? <div className={SURFACE_LAYOUT.settingsField.help}>{help}</div> : null}
      </div>
    );
  }

  return (
    <div
      className={settingsDirtyFieldClassName(dirty, cn(SURFACE_LAYOUT.settingsField.formRow, className))}
      {...settingsDirtyControlData(dirty)}
    >
      <div
        className={settingsDirtyLabelClassName(
          dirty,
          cn(SURFACE_LAYOUT.settingsField.formKey, labelAlign === "center" && "sm:self-center"),
        )}
      >
        {label}
      </div>
      <div className={SURFACE_LAYOUT.settingsField.formValue}>
        <div className={SURFACE_LAYOUT.settingsField.controlWithAside}>
          {control}
          {aside}
        </div>
        {error ? (
          <div className={SURFACE_LAYOUT.settingsField.error} role="alert">
            {error}
          </div>
        ) : null}
        {help ? <div className={SURFACE_LAYOUT.settingsField.help}>{help}</div> : null}
      </div>
    </div>
  );
}

export type SettingsReadOnlyValue = string | number | boolean | string[];

function renderReadOnlyValue(value: SettingsReadOnlyValue) {
  if (typeof value === "boolean") {
    return (
      <span className="inline-flex min-h-7 items-center rounded-md bg-background/75 px-2 py-0.5 text-xs font-medium leading-6 text-foreground">
        {value.toString()}
      </span>
    );
  }
  if (Array.isArray(value)) {
    return (
      <div className="flex flex-wrap gap-1">
        {value.map((item) => (
          <span
            key={item}
            className="inline-flex min-h-7 items-center rounded-md border border-border/70 bg-background/75 px-2 py-0.5 text-xs leading-6 text-foreground"
          >
            {item}
          </span>
        ))}
      </div>
    );
  }
  return <span className={SURFACE_LAYOUT.settingsField.scalarValue}>{value}</span>;
}

export function SettingsReadOnlyGroup(props: SettingsGroupProps) {
  return <SettingsGroup {...props} />;
}

export function SettingsReadOnlyRow({
  label,
  value,
  hint,
}: {
  label: ReactNode;
  value: SettingsReadOnlyValue;
  hint?: ReactNode;
}) {
  return (
    <div className={SURFACE_LAYOUT.settingsField.readOnlyRow}>
      <span className={SURFACE_LAYOUT.settingsField.label}>{label}</span>
      <div className={SURFACE_LAYOUT.settingsField.value}>
        {renderReadOnlyValue(value)}
        {hint ? <div className={SURFACE_LAYOUT.settingsField.help}>{hint}</div> : null}
      </div>
    </div>
  );
}

type SettingsApplyStateNoticeProps = {
  state?: SettingApplyState;
  activeValues: Array<{ label: ReactNode; value: ReactNode }>;
};

export function SettingsApplyStateNotice({ state, activeValues }: SettingsApplyStateNoticeProps) {
  const { t } = useTranslation();

  if (state !== SETTING_APPLY_STATE.PENDING_RESTART) {
    return null;
  }

  return (
    <InlineNotice variant="warning" title={t("settings.messages.pendingApplication")} className="max-w-3xl">
      <dl className="mt-2 grid gap-1 sm:grid-cols-[minmax(10rem,14rem)_minmax(0,1fr)]">
        {activeValues.map((item) => (
          <div key={String(item.label)} className="contents">
            <dt className="text-amber-800/80 dark:text-amber-200/80">{item.label}</dt>
            <dd className="font-mono text-xs">{item.value}</dd>
          </div>
        ))}
      </dl>
    </InlineNotice>
  );
}
