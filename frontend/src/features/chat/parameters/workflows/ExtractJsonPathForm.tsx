import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

export const ExtractJsonPathForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const path = typeof parsed.path === "string" ? parsed.path : "";
  // The typed text is kept as is: rebuilding it from the parsed value would requote a partly typed literal.
  const [inputText, setInputText] = useState(() =>
    Object.hasOwn(parsed, "input") ? JSON.stringify(parsed.input, null, 2) : "",
  );

  const buildParams = (nextPath: string, nextInputRaw: string): void => {
    let inputParsed: unknown;
    try {
      inputParsed = nextInputRaw.trim() ? JSON.parse(nextInputRaw) : undefined;
    } catch {
      inputParsed = nextInputRaw;
    }
    const result: Record<string, unknown> = {};
    if (inputParsed !== undefined) result.input = inputParsed;
    if (nextPath.trim()) result.path = nextPath;
    onChange(Object.keys(result).length > 0 ? JSON.stringify(result, null, 2) : "");
  };

  return (
    <div className="space-y-2">
      <div className="flex items-start gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground pt-1.5">
          {t("chat.parameters.workflows.dialog.extractJsonPathInput")}
        </Label>
        <Textarea
          className="min-h-[60px] font-mono text-xs flex-1"
          value={inputText}
          placeholder={t("chat.parameters.workflows.dialog.extractJsonPathInputPlaceholder")}
          onChange={(e) => {
            setInputText(e.target.value);
            buildParams(path, e.target.value);
          }}
        />
      </div>
      <div className="flex items-center gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground">
          {t("chat.parameters.workflows.dialog.extractJsonPathPath")}
        </Label>
        <Input
          className="h-7 text-xs flex-1 font-mono"
          value={path}
          placeholder={t("chat.parameters.workflows.dialog.extractJsonPathPathPlaceholder")}
          onChange={(e) => buildParams(e.target.value, inputText)}
        />
      </div>
      <p className="text-xs text-muted-foreground/70">
        {t("chat.parameters.workflows.dialog.extractJsonPathDescription")}
      </p>
    </div>
  );
};
