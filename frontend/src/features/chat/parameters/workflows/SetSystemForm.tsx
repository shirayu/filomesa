import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

export const SetSystemForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const contentTemplate = typeof parsed.content_template === "string" ? parsed.content_template : "";

  return (
    <div className="space-y-1">
      <Label className="text-xs text-muted-foreground">
        {t("chat.parameters.workflows.dialog.systemContentTemplate")}
      </Label>
      <Textarea
        className="min-h-[88px] text-xs"
        placeholder={t("chat.parameters.workflows.dialog.systemContentTemplatePlaceholder")}
        value={contentTemplate}
        onChange={(e) => {
          const value = e.target.value;
          if (!value) {
            onChange("");
            return;
          }
          onChange(
            JSON.stringify(
              {
                content_template: value,
              },
              null,
              2,
            ),
          );
        }}
      />
      <p className="text-xs text-muted-foreground/70">
        {t("chat.parameters.workflows.dialog.systemContentTemplateDescription")}
      </p>
    </div>
  );
};
