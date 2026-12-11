import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { isWorkflowNotificationLevel, WORKFLOW_NOTIFICATION_LEVEL } from "@/features/chat/automation/notifyLevels";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

export const NotifyUserForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const level = isWorkflowNotificationLevel(parsed.level) ? parsed.level : "";
  const messageTemplate = typeof parsed.message_template === "string" ? parsed.message_template : "";

  const buildParams = (nextLevel: string, nextMessage: string): void => {
    const result: Record<string, unknown> = {};
    if (nextLevel) result.level = nextLevel;
    if (nextMessage.trim()) result.message_template = nextMessage;
    onChange(Object.keys(result).length > 0 ? JSON.stringify(result, null, 2) : "");
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground">
          {t("chat.parameters.workflows.dialog.notifyUserLevel")}
        </Label>
        <Select value={level} onValueChange={(v) => buildParams(v, messageTemplate)}>
          <SelectTrigger className="h-8 text-xs flex-1">
            <SelectValue placeholder={t("chat.parameters.workflows.dialog.notifyUserLevelPlaceholder")} />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={WORKFLOW_NOTIFICATION_LEVEL.INFO} className="text-xs">
              {t("chat.parameters.workflows.dialog.notifyUserLevelInfo")}
            </SelectItem>
            <SelectItem value={WORKFLOW_NOTIFICATION_LEVEL.WARNING} className="text-xs">
              {t("chat.parameters.workflows.dialog.notifyUserLevelWarning")}
            </SelectItem>
            <SelectItem value={WORKFLOW_NOTIFICATION_LEVEL.ERROR} className="text-xs">
              {t("chat.parameters.workflows.dialog.notifyUserLevelError")}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
      <div className="flex items-start gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground pt-1.5">
          {t("chat.parameters.workflows.dialog.notifyUserMessageTemplate")}
        </Label>
        <Textarea
          className="min-h-[60px] text-xs flex-1"
          value={messageTemplate}
          placeholder={t("chat.parameters.workflows.dialog.notifyUserMessageTemplatePlaceholder")}
          onChange={(e) => buildParams(level, e.target.value)}
        />
      </div>
      <p className="text-xs text-muted-foreground/70">{t("chat.parameters.workflows.dialog.notifyUserDescription")}</p>
    </div>
  );
};
