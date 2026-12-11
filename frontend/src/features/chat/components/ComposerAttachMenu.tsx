import { Loader2, Paperclip, Plus, Upload } from "lucide-react";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { AUDIO_PROVIDER_FORMAT_BY_MIME, IMAGE_MIME_TYPE } from "@/types/api/contracts.gen";

/**
 * `accept` is only an OS file-picker filtering hint, not an enforcement
 * mechanism (actual acceptance is content-based, see classifyAttachmentKind).
 * "text/*" is a broad hint since any file that decodes cleanly as text is
 * accepted, not just a fixed extension list.
 */
const ACCEPTED_IMAGE_FILE_TYPES = Object.values(IMAGE_MIME_TYPE).join(",");
const ACCEPTED_ATTACHMENT_FILE_TYPES = [
  ACCEPTED_IMAGE_FILE_TYPES,
  ...Object.keys(AUDIO_PROVIDER_FORMAT_BY_MIME),
  "text/*",
].join(",");
const ACCEPTED_IMPORT_FILE_TYPES = ".json,.toml,.zip";

interface ComposerAttachMenuImportAction {
  onImport?: (file: File) => Promise<void>;
  importDisabled?: boolean;
  importing?: boolean;
}

interface ComposerAttachMenuAttachmentAction {
  disabled?: boolean;
  disabledTitle?: string;
  loading?: boolean;
}

interface ComposerAttachMenuProps {
  onFilesSelected: (files: FileList) => void;
  attachmentAction?: ComposerAttachMenuAttachmentAction;
  importAction?: ComposerAttachMenuImportAction;
  /** Decision inputs are images only, so the file picker offers no audio or text. */
  imagesOnly?: boolean;
  disabled?: boolean;
  onOpenMediaLibrary?: () => void;
  onOpenChange?: (open: boolean) => void;
}

/**
 * Attaching files and importing a chat are both already reachable via
 * drag-and-drop onto the composer; this menu is the click-driven fallback
 * for both, kept behind a single trigger instead of two permanent buttons.
 */
export const ComposerAttachMenu = ({
  onFilesSelected,
  attachmentAction: {
    disabled: attachDisabled = false,
    disabledTitle: attachDisabledTitle,
    loading: isSettingLoading = false,
  } = {},
  importAction: { onImport, importDisabled = false, importing = false } = {},
  imagesOnly = false,
  disabled = false,
  onOpenMediaLibrary,
  onOpenChange,
}: ComposerAttachMenuProps) => {
  const { t } = useTranslation();
  const attachInputRef = useRef<HTMLInputElement>(null);
  const importInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    return () => onOpenChange?.(false);
  }, [onOpenChange]);

  const handleAttachChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (files && files.length > 0) {
      onFilesSelected(files);
    }
    // Reset value to allow selecting the same file again
    e.target.value = "";
  };

  const handleImportChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file && onImport) {
      await onImport(file);
    }
  };

  const isAttachItemDisabled = disabled || attachDisabled || isSettingLoading;
  const isAttachmentDisabled = isAttachItemDisabled;
  const isImportItemDisabled = disabled || importDisabled;
  const importLabel = importing ? t("chat.actions.importing") : t("chat.actions.import");
  const isLoading = isSettingLoading || importing;
  const triggerTitle = isSettingLoading
    ? t("chat.attachment.loading")
    : importing
      ? t("chat.actions.importing")
      : t("chat.attachment.addMenu");

  return (
    <>
      <input
        ref={attachInputRef}
        type="file"
        accept={imagesOnly ? ACCEPTED_IMAGE_FILE_TYPES : ACCEPTED_ATTACHMENT_FILE_TYPES}
        multiple
        className="hidden"
        onChange={handleAttachChange}
        disabled={isAttachmentDisabled}
        aria-hidden="true"
        tabIndex={-1}
        id="file-attachment-input"
        data-testid="file-attachment-input"
      />
      {onImport && (
        <input
          ref={importInputRef}
          type="file"
          accept={ACCEPTED_IMPORT_FILE_TYPES}
          className="hidden"
          onChange={handleImportChange}
          aria-hidden="true"
          tabIndex={-1}
        />
      )}
      <DropdownMenu onOpenChange={onOpenChange}>
        <DropdownMenuTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon-lg"
            disabled={disabled || isSettingLoading}
            title={triggerTitle}
            aria-label={t("chat.attachment.addMenu")}
            aria-busy={isLoading}
          >
            {isLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Plus className="h-5 w-5" />}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem
            id="attach-file-button"
            disabled={isAttachItemDisabled}
            title={isAttachItemDisabled ? attachDisabledTitle : undefined}
            onSelect={(event) => {
              event.preventDefault();
              attachInputRef.current?.click();
            }}
          >
            <Paperclip className="h-4 w-4" />
            {t("chat.attachment.attachFile")}
          </DropdownMenuItem>
          {onOpenMediaLibrary && (
            <DropdownMenuItem
              onSelect={(event) => {
                event.preventDefault();
                onOpenMediaLibrary();
              }}
            >
              <Paperclip className="h-4 w-4" />
              {t("chat.attachment.chooseFromLibrary")}
            </DropdownMenuItem>
          )}
          {onImport && (
            <DropdownMenuItem
              disabled={isImportItemDisabled}
              onSelect={(event) => {
                event.preventDefault();
                importInputRef.current?.click();
              }}
            >
              {importing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
              {importLabel}
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
    </>
  );
};
