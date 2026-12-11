import {
  type SettingsDefaultHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultNone,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import type { VisualCategory } from "@/constants/visual-categories";
import type { MediaCleanupMode, MediaCleanupPolicy } from "@/types/api/types.gen";
import { zMediaCleanupMode } from "@/types/api/zod.gen";

export type MediaCleanupPolicySettingsValues = {
  mode: MediaCleanupMode;
  delayedSeconds: number | null;
};

type MediaCleanupPolicySettingsProps = {
  state: {
    values: MediaCleanupPolicySettingsValues;
    allowedModes: readonly MediaCleanupMode[];
    isDirty: boolean;
    delayedSecondsError?: string;
  };
  actions: {
    onModeChange: (mode: MediaCleanupMode) => void;
    onDelayedSecondsChange: (seconds: number | null) => void;
  };
  copy: {
    sectionTitle: string;
    description: string;
    policyLabel: string;
    delayedSecondsLabel: string;
    inheritCurrentLabel: string;
    modeLabels: Record<MediaCleanupMode, string>;
  };
  status?: {
    effectivePolicy: MediaCleanupPolicy;
  };
  /** Optional hint under the mode (the admin page shows the shipped default here). */
  defaultHint: SettingsDefaultHint;
  category?: VisualCategory;
  headingLevel?: "h2" | "h3";
};

function formatPolicy(policy: MediaCleanupPolicy, modeLabels: Record<MediaCleanupMode, string>): string {
  if (policy.mode !== "delayed" || policy.delayed_seconds == null) {
    return modeLabels[policy.mode];
  }

  const seconds = policy.delayed_seconds;
  const units = [
    { unit: "day" as const, seconds: 86_400 },
    { unit: "hour" as const, seconds: 3_600 },
    { unit: "minute" as const, seconds: 60 },
    { unit: "second" as const, seconds: 1 },
  ];
  const selectedUnit = units.find((candidate) => seconds % candidate.seconds === 0) ?? units.at(-1);
  if (!selectedUnit) return modeLabels.delayed;

  const formattedDuration = new Intl.NumberFormat(undefined, {
    style: "unit",
    unit: selectedUnit.unit,
    unitDisplay: "long",
  }).format(seconds / selectedUnit.seconds);
  return `${modeLabels.delayed} (${formattedDuration})`;
}

export function MediaCleanupPolicySettings({
  state,
  actions,
  copy,
  status,
  defaultHint,
  category,
  headingLevel,
}: MediaCleanupPolicySettingsProps) {
  const { values, allowedModes, isDirty, delayedSecondsError } = state;
  const modeOptions = zMediaCleanupMode.options.filter((mode) => allowedModes.includes(mode));
  const isDelayed = values.mode === "delayed";
  const modeLabel = (mode: MediaCleanupMode) => {
    if (mode !== "inherit" || !status) return copy.modeLabels[mode];
    return `${copy.modeLabels[mode]} (${copy.inheritCurrentLabel}: ${formatPolicy(status.effectivePolicy, copy.modeLabels)})`;
  };

  return (
    <SettingsGroup title={copy.sectionTitle} headingLevel={headingLevel} category={category}>
      <p className="mb-4 text-sm text-muted-foreground">{copy.description}</p>
      <SettingsFormRow
        dirty={isDirty}
        layout={{ labelAlign: "center" }}
        label={<Label className={settingsDirtyLabelClassName(isDirty)}>{copy.policyLabel}</Label>}
        control={
          <RadioGroup
            value={values.mode}
            aria-label={copy.policyLabel}
            className="flex flex-col gap-3"
            onValueChange={(value) => {
              const mode = modeOptions.find((candidate) => candidate === value);
              if (mode) actions.onModeChange(mode);
            }}
          >
            {modeOptions.map((mode) => {
              const id = `media-cleanup-policy-${mode}`;
              return (
                <div key={mode} className="flex items-center gap-2">
                  <RadioGroupItem value={mode} id={id} {...settingsDirtyControlData(isDirty)} />
                  <Label htmlFor={id} className="cursor-pointer font-normal">
                    {modeLabel(mode)}
                  </Label>
                </div>
              );
            })}
          </RadioGroup>
        }
        defaultHint={defaultHint}
      />
      {isDelayed ? (
        <SettingsFormRow
          dirty={isDirty}
          label={
            <Label htmlFor="media-cleanup-policy-delayed-seconds" className={settingsDirtyLabelClassName(isDirty)}>
              {copy.delayedSecondsLabel}
            </Label>
          }
          control={
            <Input
              id="media-cleanup-policy-delayed-seconds"
              type="number"
              min={1}
              step={1}
              value={values.delayedSeconds ?? ""}
              onChange={(event) =>
                actions.onDelayedSecondsChange(
                  event.target.value === "" ? null : Number.parseInt(event.target.value, 10),
                )
              }
              className={settingsDirtyFieldClassName(
                isDirty,
                `${SURFACE_LAYOUT.settingsField.numericControl} ${delayedSecondsError ? "border-destructive" : ""}`,
              )}
              {...settingsDirtyControlData(isDirty)}
            />
          }
          defaultHint={settingsDefaultNone("composite")}
          feedback={{ error: delayedSecondsError }}
        />
      ) : null}
    </SettingsGroup>
  );
}
