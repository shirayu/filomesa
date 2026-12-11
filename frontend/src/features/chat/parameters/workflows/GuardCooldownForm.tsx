import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

export const GuardCooldownForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const cooldownMs = typeof parsed.cooldown_ms === "number" ? String(parsed.cooldown_ms) : "";

  return (
    <div className="space-y-1">
      <div className="flex items-center gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground">
          {t("chat.parameters.workflows.dialog.guardCooldownMs")}
        </Label>
        <Input
          type="number"
          min={1}
          step={1}
          className="h-7 text-xs flex-1"
          value={cooldownMs}
          onChange={(event) => {
            const value = event.target.value;
            if (!value.trim()) {
              onChange("");
              return;
            }
            const parsed = Number.parseInt(value, 10);
            onChange(JSON.stringify({ cooldown_ms: Number.isFinite(parsed) ? Math.max(parsed, 1) : 1 }, null, 2));
          }}
        />
      </div>
      <p className="text-xs text-muted-foreground/70">
        {t("chat.parameters.workflows.dialog.guardCooldownDescription")}
      </p>
    </div>
  );
};
