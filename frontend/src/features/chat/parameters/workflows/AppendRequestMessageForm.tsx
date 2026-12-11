import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { SelectContent, SelectTrigger, SelectValue, TypedSelect, TypedSelectItem } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { MESSAGE_ROLE, MESSAGE_ROLE_VALUES, type MessageRole } from "@/types/api/contracts.gen";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

const isMessageRole = (value: unknown): value is MessageRole =>
  typeof value === "string" && MESSAGE_ROLE_VALUES.some((role) => role === value);

const serialize = (role: MessageRole, contentTemplate: string): string => {
  const next: Record<string, unknown> = {};
  if (role) {
    next.role = role;
  }
  if (contentTemplate || Object.keys(next).length > 0) {
    next.content_template = contentTemplate;
  }
  return Object.keys(next).length > 0 ? JSON.stringify(next, null, 2) : "";
};

export const AppendRequestMessageForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const role = isMessageRole(parsed.role) ? parsed.role : MESSAGE_ROLE.USER;
  const contentTemplate = typeof parsed.content_template === "string" ? parsed.content_template : "";
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Label className="text-xs w-24 shrink-0 text-muted-foreground">
          {t("chat.parameters.workflows.dialog.appendRequestMessageRole")}
        </Label>
        <TypedSelect
          allowedValues={MESSAGE_ROLE_VALUES}
          value={role}
          onValueChange={(nextRole) => onChange(serialize(nextRole, contentTemplate))}
        >
          <SelectTrigger className="h-7 text-xs flex-1">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <TypedSelectItem value={MESSAGE_ROLE.USER} className="text-xs">
              user
            </TypedSelectItem>
            <TypedSelectItem value={MESSAGE_ROLE.ASSISTANT} className="text-xs">
              assistant
            </TypedSelectItem>
          </SelectContent>
        </TypedSelect>
      </div>
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.appendRequestMessageContentTemplate")}
        </Label>
        <Textarea
          className="min-h-[88px] text-xs"
          placeholder={t("chat.parameters.workflows.dialog.appendRequestMessageContentTemplatePlaceholder")}
          value={contentTemplate}
          onChange={(event) => onChange(serialize(role, event.target.value))}
        />
        <p className="text-xs text-muted-foreground/70">
          {t("chat.parameters.workflows.dialog.appendRequestMessageContentTemplateDescription")}
        </p>
      </div>
    </div>
  );
};
