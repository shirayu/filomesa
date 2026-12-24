import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { asObject, asOptionalObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

export const SetVarForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));

  const name = typeof parsed.name === "string" ? parsed.name : "";
  const fromObj = asOptionalObject(parsed.from);
  const mode: "value" | "from" = fromObj ? "from" : "value";
  // The typed text is kept as is: rebuilding it from the parsed value would requote a partly typed literal.
  const [valueText, setValueText] = useState(() => (parsed.value !== undefined ? JSON.stringify(parsed.value) : ""));
  const fromVar = typeof fromObj?.var === "string" ? fromObj.var : "";

  const serialize = (newName: string, newMode: "value" | "from", newValue: string, newFromVar: string) => {
    if (!newName) {
      onChange("");
      return;
    }
    const params: Record<string, unknown> = { name: newName };
    if (newMode === "from") {
      if (newFromVar) params.from = { var: newFromVar };
    } else if (newValue) {
      try {
        params.value = JSON.parse(newValue);
      } catch {
        params.value = newValue;
      }
    }
    onChange(JSON.stringify(params, null, 2));
  };

  return (
    <div className="space-y-2">
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <Label className="text-xs w-20 shrink-0 text-muted-foreground">
            {t("chat.parameters.workflows.dialog.varName")}
          </Label>
          <Input
            className="h-7 text-xs flex-1"
            placeholder={t("chat.parameters.workflows.dialog.varNamePlaceholder")}
            value={name}
            onChange={(e) => serialize(e.target.value, mode, valueText, fromVar)}
          />
        </div>
        <p className="text-xs text-muted-foreground/70">{t("chat.parameters.workflows.dialog.varNameDescription")}</p>
      </div>
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <Label className="text-xs w-20 shrink-0 text-muted-foreground">
            {t("chat.parameters.workflows.dialog.varSource")}
          </Label>
          <TypedSelect
            allowedValues={["value", "from"] as const}
            value={mode}
            onValueChange={(nextMode) => serialize(name, nextMode, valueText, fromVar)}
          >
            <SelectTrigger className="h-7 text-xs flex-1">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="value" className="text-xs">
                {t("chat.parameters.workflows.dialog.varSourceLiteral")}
              </SelectItem>
              <SelectItem value="from" className="text-xs">
                {t("chat.parameters.workflows.dialog.varSourceFromVar")}
              </SelectItem>
            </SelectContent>
          </TypedSelect>
        </div>
        <p className="text-xs text-muted-foreground/70">{t("chat.parameters.workflows.dialog.varSourceDescription")}</p>
      </div>
      {mode === "value" ? (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">{t("chat.parameters.workflows.dialog.varValue")}</Label>
          <Textarea
            className="min-h-[60px] font-mono text-xs"
            placeholder={t("chat.parameters.workflows.dialog.varValuePlaceholder")}
            value={valueText}
            onChange={(e) => {
              setValueText(e.target.value);
              serialize(name, "value", e.target.value, fromVar);
            }}
          />
          <p className="text-xs text-muted-foreground/70">
            {t("chat.parameters.workflows.dialog.varValueDescription")}
          </p>
        </div>
      ) : (
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Label className="text-xs w-20 shrink-0 text-muted-foreground">
              {t("chat.parameters.workflows.dialog.varFromPath")}
            </Label>
            <Input
              className="h-7 text-xs flex-1"
              placeholder={t("chat.parameters.workflows.dialog.varFromPathPlaceholder")}
              value={fromVar}
              onChange={(e) => serialize(name, "from", valueText, e.target.value)}
            />
          </div>
          <p className="text-xs text-muted-foreground/70">
            {t("chat.parameters.workflows.dialog.varFromPathDescription")}
          </p>
        </div>
      )}
    </div>
  );
};
