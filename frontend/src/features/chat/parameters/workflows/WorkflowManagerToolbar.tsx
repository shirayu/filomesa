import { Download, Ellipsis, LibraryBig, Plus, Upload } from "lucide-react";
import { type ChangeEvent, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

interface WorkflowManagerToolbarProps {
  isEditable: boolean;
  onExport: () => void;
  onImport: (content: string) => Promise<void>;
  onNew: () => void;
  onOpenPresets: () => void;
  onOverlayOpenChange?: (open: boolean) => void;
}

export const WorkflowManagerToolbar = ({
  isEditable,
  onExport,
  onImport,
  onNew,
  onOpenPresets,
  onOverlayOpenChange,
}: WorkflowManagerToolbarProps) => {
  const { t } = useTranslation();
  const importFileInputRef = useRef<HTMLInputElement | null>(null);

  const handleImportFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      const content = e.target?.result;
      if (typeof content === "string") void onImport(content);
    };
    reader.readAsText(file);
    event.target.value = "";
  };

  return (
    <div className="flex items-center justify-end gap-2">
      <DropdownMenu onOpenChange={onOverlayOpenChange}>
        <DropdownMenuTrigger asChild>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="touch-target size-11 md:size-9 shrink-0"
            disabled={!isEditable}
            aria-label={t("chat.parameters.workflows.moreActions")}
          >
            <Ellipsis className="h-4 w-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem className="min-h-11" onSelect={onExport} disabled={!isEditable}>
            <Download className="h-4 w-4" />
            {t("chat.parameters.workflows.dialog.exportWorkflow")}
          </DropdownMenuItem>
          <DropdownMenuItem
            className="min-h-11"
            onSelect={() => importFileInputRef.current?.click()}
            disabled={!isEditable}
          >
            <Upload className="h-4 w-4" />
            {t("chat.parameters.workflows.dialog.importWorkflow")}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button
        type="button"
        size="icon"
        variant="ghost"
        className="touch-target size-11 md:size-9 shrink-0"
        onClick={onOpenPresets}
        disabled={!isEditable}
        aria-label={t("chat.parameters.workflows.presets.button")}
      >
        <LibraryBig className="h-4 w-4" />
      </Button>
      <Button
        type="button"
        size="icon"
        variant="ghost"
        className="touch-target size-11 md:size-9 shrink-0"
        onClick={onNew}
        disabled={!isEditable}
        aria-label={t("chat.parameters.workflows.new")}
      >
        <Plus className="h-4 w-4" />
      </Button>
      <input
        ref={importFileInputRef}
        type="file"
        accept=".json,.jsonl,application/json"
        className="hidden"
        onChange={handleImportFileChange}
      />
    </div>
  );
};
