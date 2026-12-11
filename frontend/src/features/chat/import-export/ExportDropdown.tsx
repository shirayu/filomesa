import { ChevronDown, Download } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Switch } from "@/components/ui/switch";
import { CHAT_EXPORT_SCOPE, type ChatExportScope } from "@/types/api/contracts.gen";
import type { ChatExportFormat } from "@/types/api/types.gen";

// lint: props-count-exempt - Export controls combine format, scope, and media selection for one download workflow.
interface ExportDropdownProps {
  exportFormat: ChatExportFormat;
  onFormatChange: (format: ChatExportFormat) => void;
  exportScope: ChatExportScope;
  onScopeChange: (scope: ChatExportScope) => void;
  includeMedia: boolean;
  onIncludeMediaChange: (value: boolean) => void;
  onExport: () => void;
  disabled?: boolean;
  isExporting?: boolean;
}

export const ExportDropdown = ({
  exportFormat,
  onFormatChange,
  exportScope,
  onScopeChange,
  includeMedia,
  onIncludeMediaChange,
  onExport,
  disabled = false,
  isExporting = false,
}: ExportDropdownProps) => {
  const { t } = useTranslation();
  const exportDisabled = disabled || isExporting;
  const handleScopeToggle = (fullTree: boolean) => {
    onScopeChange(fullTree ? CHAT_EXPORT_SCOPE.FULL_TREE : CHAT_EXPORT_SCOPE.ACTIVE_PATH);
  };
  const exportButtonLabel = isExporting
    ? t("chat.actions.preparingExport")
    : t("chat.actions.export", { format: exportFormat.toUpperCase() });
  return (
    <div className="flex items-center">
      <Button
        variant="ghost"
        onClick={onExport}
        disabled={exportDisabled}
        size="icon-sm"
        className="rounded-r-none"
        title={exportButtonLabel}
        aria-label={exportButtonLabel}
        aria-busy={isExporting}
      >
        <Download className="h-4 w-4" />
      </Button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            disabled={exportDisabled}
            size="icon-sm"
            hitArea="none"
            className="h-8 w-4 min-w-4 rounded-l-none px-0"
            title={t("chat.actions.changeExportFormat")}
          >
            <ChevronDown className="h-3 w-3" />
            <span className="sr-only">{t("chat.actions.changeExportFormat")}</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <div className="space-y-1" role="radiogroup" aria-label={t("chat.actions.changeExportFormat")}>
            <label className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent">
              <input
                type="radio"
                name="chat-export-format"
                value="json"
                checked={exportFormat === "json"}
                onChange={() => onFormatChange("json")}
                disabled={exportDisabled}
              />
              <span>JSON</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent">
              <input
                type="radio"
                name="chat-export-format"
                value="toml"
                checked={exportFormat === "toml"}
                onChange={() => onFormatChange("toml")}
                disabled={exportDisabled}
              />
              <span>TOML</span>
            </label>
          </div>
          <hr className="-mx-1 my-1 border-0 border-t border-muted" />
          <label
            htmlFor="chat-export-scope-full-tree"
            className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent"
          >
            <Switch
              id="chat-export-scope-full-tree"
              checked={exportScope === CHAT_EXPORT_SCOPE.FULL_TREE}
              onCheckedChange={handleScopeToggle}
              disabled={exportDisabled}
              size="sm"
              aria-label={t("chat.actions.exportScopeFullTree")}
            />
            <span>{t("chat.actions.exportScopeFullTree")}</span>
          </label>
          <label
            htmlFor="chat-export-include-media"
            className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-sm hover:bg-accent"
          >
            <Switch
              id="chat-export-include-media"
              checked={includeMedia}
              onCheckedChange={onIncludeMediaChange}
              disabled={exportDisabled}
              size="sm"
              aria-label={t("chat.actions.exportIncludeMedia")}
            />
            <span>{t("chat.actions.exportIncludeMedia")}</span>
          </label>
        </DropdownMenuContent>
      </DropdownMenu>
      {isExporting ? (
        <span className="ml-2 text-xs text-muted-foreground" role="status" aria-live="polite">
          {t("chat.actions.preparingExport")}
        </span>
      ) : null}
    </div>
  );
};
