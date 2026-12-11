import { X } from "lucide-react";
import {
  type SettingsDefaultHint,
  SettingsFormRow,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
} from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ContextWindowOverride } from "@/types/api/types.gen";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

export type ContextWindowOverrideRowErrorKey = "modelIdRequired" | "modelIdDuplicate" | "tokensInvalid";

export function validateContextWindowOverrides(
  overrides: ContextWindowOverride[],
): (ContextWindowOverrideRowErrorKey[] | null)[] {
  const modelIdOccurrences = new Map<string, number>();
  for (const override of overrides) {
    if (override.model_id.length === 0) continue;
    modelIdOccurrences.set(override.model_id, (modelIdOccurrences.get(override.model_id) ?? 0) + 1);
  }

  return overrides.map((override) => {
    const errors: ContextWindowOverrideRowErrorKey[] = [];
    if (override.model_id.length === 0) {
      errors.push("modelIdRequired");
    } else if ((modelIdOccurrences.get(override.model_id) ?? 0) > 1) {
      errors.push("modelIdDuplicate");
    }
    if (!Number.isInteger(override.context_window_tokens) || override.context_window_tokens <= 0) {
      errors.push("tokensInvalid");
    }
    return errors.length > 0 ? errors : null;
  });
}

function contextWindowOverrideErrorMessage(errorKey: ContextWindowOverrideRowErrorKey, t: (key: string) => string) {
  switch (errorKey) {
    case "modelIdRequired":
      return t("settings.fields.contextWindowOverridesModelIdRequiredError");
    case "modelIdDuplicate":
      return t("settings.fields.contextWindowOverridesModelIdDuplicateError");
    case "tokensInvalid":
      return t("settings.fields.contextWindowOverridesTokensInvalidError");
  }
}

type ContextWindowOverrideListValue = {
  overrides: ContextWindowOverride[];
  errors: (ContextWindowOverrideRowErrorKey[] | null)[];
  dirty?: boolean;
  dirtyItems?: boolean[];
};

type ContextWindowOverrideListEditorProps = {
  value: ContextWindowOverrideListValue;
  defaultHint: SettingsDefaultHint;
  actions: {
    onUpdate: (index: number, override: ContextWindowOverride) => void;
    onRemove: (index: number) => void;
    onAdd: () => void;
  };
  t: (key: string) => string;
};

export function ContextWindowOverrideListEditor({
  value: { overrides, errors, dirty = false, dirtyItems = [] },
  defaultHint,
  actions: { onUpdate, onRemove, onAdd },
  t,
}: ContextWindowOverrideListEditorProps) {
  return (
    <SettingsFormRow
      defaultHint={defaultHint}
      dirty={dirty}
      label={<Label>{t("settings.fields.contextWindowOverrides")}</Label>}
      control={
        <div className="space-y-2">
          {overrides.map((override, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: stable during edit session
            <div key={i} className="space-y-1">
              <div className="flex items-start gap-2">
                <Input
                  value={override.model_id}
                  onChange={(e) => onUpdate(i, { ...override, model_id: trustedWireModelId(e.target.value) })}
                  placeholder={t("settings.fields.contextWindowOverridesModelIdPlaceholder")}
                  aria-label={t("settings.fields.contextWindowOverridesModelIdLabel")}
                  className={settingsDirtyFieldClassName(
                    Boolean(dirtyItems[i]),
                    `flex-1 font-mono text-sm ${errors[i] ? "border-destructive" : ""}`,
                  )}
                  {...settingsDirtyControlData(Boolean(dirtyItems[i]))}
                />
                <Input
                  type="number"
                  value={override.context_window_tokens}
                  onChange={(e) =>
                    onUpdate(i, { ...override, context_window_tokens: trustedTokenCount(e.target.valueAsNumber) })
                  }
                  placeholder={t("settings.fields.contextWindowOverridesTokensPlaceholder")}
                  aria-label={t("settings.fields.contextWindowOverridesTokensLabel")}
                  className={settingsDirtyFieldClassName(
                    Boolean(dirtyItems[i]),
                    `${SURFACE_LAYOUT.settingsField.numericControl} font-mono text-sm ${
                      errors[i] ? "border-destructive" : ""
                    }`,
                  )}
                  {...settingsDirtyControlData(Boolean(dirtyItems[i]))}
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="mt-0.5 h-9 px-2 text-muted-foreground hover:text-foreground"
                  onClick={() => onRemove(i)}
                  aria-label={t("settings.fields.contextWindowOverridesRemoveLabel")}
                >
                  <X className="h-3.5 w-3.5" />
                </Button>
              </div>
              {errors[i] && (
                <p className="text-xs text-destructive">
                  {errors[i]?.map((errorKey) => contextWindowOverrideErrorMessage(errorKey, t)).join(" ")}
                </p>
              )}
            </div>
          ))}
          <Button type="button" variant="outline" size="sm" onClick={onAdd}>
            + {t("settings.fields.contextWindowOverrides")}
          </Button>
        </div>
      }
    />
  );
}
