import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

const serialize = (input: string, trim: boolean, dropEmpty: boolean, maxItems: string): string => {
  const next: Record<string, unknown> = {};
  if (input.length > 0) next.input = input;
  next.split = "lines";
  next.trim = trim;
  next.drop_empty = dropEmpty;
  const parsed = Number.parseInt(maxItems, 10);
  if (maxItems.length > 0 && Number.isInteger(parsed) && parsed > 0) {
    next.max_items = parsed;
  }
  return JSON.stringify(next, null, 2);
};

export const TransformTextListForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));

  const input = typeof parsed.input === "string" ? parsed.input : "";
  const trim = typeof parsed.trim === "boolean" ? parsed.trim : true;
  const dropEmpty = typeof parsed.drop_empty === "boolean" ? parsed.drop_empty : true;
  const maxItems = typeof parsed.max_items === "number" ? String(parsed.max_items) : "";

  const update = (overrides: { input?: string; trim?: boolean; dropEmpty?: boolean; maxItems?: string }) => {
    onChange(
      serialize(
        overrides.input ?? input,
        overrides.trim ?? trim,
        overrides.dropEmpty ?? dropEmpty,
        overrides.maxItems ?? maxItems,
      ),
    );
  };

  return (
    <div className="space-y-2">
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextListInput")}
        </Label>
        <Textarea
          className="min-h-[80px] text-xs"
          placeholder={t("chat.parameters.workflows.dialog.transformTextListInputPlaceholder")}
          value={input}
          onChange={(e) => update({ input: e.target.value })}
        />
      </div>

      <div className="flex items-center justify-between gap-3 rounded border border-border/70 p-2">
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.transformTextListTrim")}
          </Label>
          <p className="text-xs text-muted-foreground/70">
            {t("chat.parameters.workflows.dialog.transformTextListTrimDescription")}
          </p>
        </div>
        <Switch checked={trim} onCheckedChange={(checked) => update({ trim: checked })} />
      </div>

      <div className="flex items-center justify-between gap-3 rounded border border-border/70 p-2">
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.transformTextListDropEmpty")}
          </Label>
          <p className="text-xs text-muted-foreground/70">
            {t("chat.parameters.workflows.dialog.transformTextListDropEmptyDescription")}
          </p>
        </div>
        <Switch checked={dropEmpty} onCheckedChange={(checked) => update({ dropEmpty: checked })} />
      </div>

      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextListMaxItems")}
        </Label>
        <Input
          className="h-7 text-xs"
          type="number"
          min={1}
          placeholder={t("chat.parameters.workflows.dialog.transformTextListMaxItemsPlaceholder")}
          value={maxItems}
          onChange={(e) => update({ maxItems: e.target.value })}
        />
      </div>
    </div>
  );
};
