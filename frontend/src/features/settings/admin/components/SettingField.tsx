import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Badge } from "@/components/ui/badge";

export type SettingValue = string | number | boolean | string[];

function renderFieldValue(value: SettingValue) {
  if (typeof value === "boolean") {
    return <Badge variant={value ? "default" : "secondary"}>{value.toString()}</Badge>;
  }
  if (Array.isArray(value)) {
    return (
      <div className="flex flex-wrap gap-1">
        {value.map((item) => (
          <Badge key={item} variant="outline">
            {item}
          </Badge>
        ))}
      </div>
    );
  }
  if (typeof value === "string" && value.includes("***")) {
    return <span className={SURFACE_LAYOUT.settingsField.scalarValue}>***</span>;
  }
  return <span className={SURFACE_LAYOUT.settingsField.scalarValue}>{value}</span>;
}

export function SettingField({ label, value }: { label: string; value: SettingValue }) {
  return (
    <div className={SURFACE_LAYOUT.settingsField.readOnlyRow}>
      <span className={SURFACE_LAYOUT.settingsField.label}>{label}</span>
      <div className={SURFACE_LAYOUT.settingsField.value}>{renderFieldValue(value)}</div>
    </div>
  );
}

/**
 * Shows the currently active value. If the backend reports a configured value
 * pending application, it is shown below as the "after restart" value.
 * Restricted to string | number since these are simple scalar settings
 * (policy enums, thresholds) — not the array/boolean cases renderFieldValue
 * also handles.
 */
export function SettingFieldWithPending({
  label,
  activeValue,
  configuredValue,
  isPending,
  afterRestartLabel,
}: {
  label: string;
  activeValue: string | number;
  configuredValue: string | number;
  isPending: boolean;
  afterRestartLabel: string;
}) {
  return (
    <div className={SURFACE_LAYOUT.settingsField.readOnlyRow}>
      <span className={SURFACE_LAYOUT.settingsField.label}>{label}</span>
      <div className={SURFACE_LAYOUT.settingsField.pendingValue}>
        <span className={SURFACE_LAYOUT.settingsField.scalarValue}>{activeValue}</span>
        {isPending && (
          <span className="text-xs text-amber-600 dark:text-amber-400">
            {afterRestartLabel}: {configuredValue}
          </span>
        )}
      </div>
    </div>
  );
}
