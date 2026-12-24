import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { JsonEditorSurface, type JsonEditorSurfaceProps } from "@/components/ui/json-editor-surface";
import { cn } from "@/lib/utils";

/** The pretty-printed form of the text, or null when it is not JSON. */
const formatJson = (text: string): string | null => {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return null;
  }
};

/**
 * Editor for a field whose value is JSON: highlighted while typing, reformatted only on request.
 * The text stays owned by the caller, which also owns validation and reports it through `isInvalid`.
 */
export const JsonEditor = ({ className, ...surfaceProps }: JsonEditorSurfaceProps & { className?: string }) => {
  const { t } = useTranslation();
  const { value, onChange } = surfaceProps;
  const formatted = formatJson(value);

  return (
    <div className={cn("min-w-0 space-y-1", className)}>
      <JsonEditorSurface {...surfaceProps} />
      <div className="flex justify-end">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-6 px-2 text-xs"
          disabled={formatted === null || formatted === value}
          onClick={() => {
            if (formatted !== null) onChange(formatted);
          }}
        >
          {t("common.actions.formatJson")}
        </Button>
      </div>
    </div>
  );
};
