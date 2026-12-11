import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

const DEFAULT_CHIP_CLASS =
  "inline-flex max-w-full items-center whitespace-pre-wrap break-words rounded-md border border-border/70 bg-muted/60 px-2 py-0.5 font-mono text-xs text-foreground";

/**
 * Shows the shipped default beside a setting only while the current value differs, and offers to put it back.
 * Resetting only changes the form input; saving stays with the form's normal save action.
 */
export function DefaultValueHint({
  defaultValue,
  currentValue,
  onReset,
  formatValue = String,
  defaultLabel,
}: {
  /** `null` means the shipped default is "not set". */
  defaultValue: number | string | boolean | null;
  currentValue: number | string | boolean | null | undefined;
  onReset: () => void;
  formatValue?: (value: number) => string;
  /** Display text for the default, for values whose raw form is not human-readable (enums, empty lists). */
  defaultLabel?: string;
}) {
  const { t } = useTranslation();
  const formattedDefault =
    defaultLabel ??
    (defaultValue === null
      ? t("settings.defaults.notSet")
      : typeof defaultValue === "boolean"
        ? defaultValue
          ? t("settings.defaults.enabled")
          : t("settings.defaults.disabled")
        : typeof defaultValue === "number"
          ? formatValue(defaultValue)
          : defaultValue);
  const chipText = t("settings.defaults.default", { value: formattedDefault });
  const chip = <span className={DEFAULT_CHIP_CLASS}>{chipText}</span>;
  const matchesDefault = (() => {
    if (defaultValue === null) return currentValue === null || currentValue === "";
    if (typeof defaultValue === "number") {
      const isBlank = currentValue === null || (typeof currentValue === "string" && currentValue.trim() === "");
      return !isBlank && Number(currentValue) === defaultValue;
    }
    return currentValue === defaultValue;
  })();
  // Nothing to show when the value already is the default. A value that has not loaded yet is unknown,
  // so it must not offer a reset that would dirty the form.
  if (matchesDefault || currentValue === undefined) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {chip}
      <Button type="button" variant="link" size="sm" className="h-auto p-0" onClick={onReset}>
        {t("settings.defaults.reset")}
      </Button>
    </span>
  );
}
