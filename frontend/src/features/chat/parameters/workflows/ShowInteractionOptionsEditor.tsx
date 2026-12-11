import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export interface OptionRow {
  id: string;
  label: string;
  value: string;
}

// lint: primitive-type-exempt - workflow UI option identifier
let nextOptionId = 0;
const newOptionId = () => `opt-${(nextOptionId++).toString()}`;

export const parseOptions = (raw: unknown): OptionRow[] => {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((item) => {
    if (typeof item === "object" && item !== null) {
      const { label, value } = item as Record<string, unknown>;
      if (typeof label === "string" && typeof value === "string") return [{ id: newOptionId(), label, value }];
    }
    return [];
  });
};

interface OptionsEditorProps {
  options: OptionRow[];
  onChangeOptions: (next: OptionRow[]) => void;
}

export const OptionsEditor = ({ options, onChangeOptions }: OptionsEditorProps) => {
  const { t } = useTranslation();
  return (
    <>
      {options.map((opt) => (
        <div key={opt.id} className="flex gap-1">
          <Input
            className="h-7 text-xs"
            placeholder={t("chat.parameters.workflows.dialog.showInteractionOptionsLabelPlaceholder")}
            value={opt.label}
            onChange={(e) =>
              onChangeOptions(options.map((o) => (o.id === opt.id ? { ...o, label: e.target.value } : o)))
            }
          />
          <Input
            className="h-7 text-xs"
            placeholder={t("chat.parameters.workflows.dialog.showInteractionOptionsValuePlaceholder")}
            value={opt.value}
            onChange={(e) =>
              onChangeOptions(options.map((o) => (o.id === opt.id ? { ...o, value: e.target.value } : o)))
            }
          />
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="shrink-0"
            onClick={() => onChangeOptions(options.filter((o) => o.id !== opt.id))}
          >
            x
          </Button>
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="h-7 text-xs"
        onClick={() => onChangeOptions([...options, { id: newOptionId(), label: "", value: "" }])}
      >
        {t("chat.parameters.workflows.dialog.showInteractionOptionsAddOption")}
      </Button>
    </>
  );
};
