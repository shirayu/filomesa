import { ArrowRightFromLine, Check, ChevronDown, Loader2, Send, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";

export interface MessageEditorToolbarDisabled {
  cancel?: boolean;
  save: boolean;
  submit: boolean;
}

type MessageEditorToolbarProps = {
  messageRole: Message["role"];
  isSaving: boolean;
  availability: {
    disabled: MessageEditorToolbarDisabled;
    persistedMutationUnavailableReason?: string;
  };
  actions: {
    showAssistantContinue?: boolean;
    canKeepDescendants?: boolean;
    onCancel: () => void;
    onSave: () => void;
    onSaveWithDescendants?: () => void;
    onSaveMenuOpenChange?: (open: boolean) => void;
    onSubmit?: () => void;
  };
};

type SaveControlProps = {
  canKeepDescendants: boolean;
  disabled: boolean;
  isSaving: boolean;
  onSave: () => void;
  onSaveWithDescendants?: () => void;
  onSaveMenuOpenChange?: (open: boolean) => void;
  persistedMutationUnavailableReason?: string;
};

const SaveControl = ({
  canKeepDescendants,
  disabled,
  isSaving,
  onSave,
  onSaveWithDescendants,
  onSaveMenuOpenChange,
  persistedMutationUnavailableReason,
}: SaveControlProps) => {
  const { t } = useTranslation();
  const saveButton = (
    <Button
      variant="default"
      size="sm"
      onClick={onSave}
      disabled={disabled}
      title={persistedMutationUnavailableReason}
      className="h-8"
    >
      {isSaving ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Check className="h-4 w-4 mr-1" />}
      {isSaving ? t("common.states.saving") : t("common.actions.save")}
    </Button>
  );

  if (!canKeepDescendants || !onSaveWithDescendants) return saveButton;

  return (
    <div className="flex items-center">
      <Button
        variant="default"
        size="sm"
        onClick={onSave}
        disabled={disabled}
        title={persistedMutationUnavailableReason}
        className="h-8 rounded-r-none"
      >
        {isSaving ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Check className="h-4 w-4 mr-1" />}
        {isSaving ? t("common.states.saving") : t("common.actions.save")}
      </Button>
      <DropdownMenu onOpenChange={onSaveMenuOpenChange}>
        <DropdownMenuTrigger asChild>
          <Button
            variant="default"
            size="icon-sm"
            hitArea="none"
            disabled={disabled}
            title={t("chat.edit.saveOptions")}
            className="h-8 w-6 min-w-6 rounded-l-none border-l border-primary-foreground/30 px-1"
          >
            <ChevronDown className="h-3 w-3" />
            <span className="sr-only">{t("chat.edit.saveOptions")}</span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" data-inline-message-editor-interaction="retain">
          <DropdownMenuItem onSelect={onSaveWithDescendants}>{t("chat.edit.keepDescendants")}</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
};

/**
 * Renders inline message editor action buttons.
 */
export const MessageEditorToolbar = ({ messageRole, isSaving, availability, actions }: MessageEditorToolbarProps) => {
  const { t } = useTranslation();
  const { disabled, persistedMutationUnavailableReason } = availability;
  const {
    onCancel,
    onSave,
    onSaveWithDescendants,
    onSaveMenuOpenChange,
    onSubmit,
    canKeepDescendants = false,
    showAssistantContinue = false,
  } = actions;
  const { cancel: isCancelDisabled = false, save: isSaveDisabled, submit: isSubmitDisabled } = disabled;

  return (
    <div className="flex gap-2 justify-end">
      <Button variant="ghost" size="sm" onClick={onCancel} disabled={isCancelDisabled} className="h-8">
        <X className="h-4 w-4 mr-1" />
        {t("common.actions.cancel")}
      </Button>
      <SaveControl
        canKeepDescendants={canKeepDescendants}
        disabled={isSaveDisabled}
        isSaving={isSaving}
        onSave={onSave}
        onSaveWithDescendants={onSaveWithDescendants}
        onSaveMenuOpenChange={onSaveMenuOpenChange}
        persistedMutationUnavailableReason={persistedMutationUnavailableReason}
      />
      {messageRole === MESSAGE_ROLE.USER && onSubmit ? (
        <Button
          variant="default"
          size="sm"
          onClick={onSubmit}
          disabled={isSubmitDisabled}
          title={persistedMutationUnavailableReason}
          className="h-8"
        >
          {isSaving ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Send className="h-4 w-4 mr-1" />}
          {isSaving ? t("chat.actions.resending") : t("chat.actions.resend")}
        </Button>
      ) : null}
      {messageRole === MESSAGE_ROLE.ASSISTANT && showAssistantContinue && onSubmit ? (
        <Button
          variant="default"
          size="sm"
          onClick={onSubmit}
          disabled={isSubmitDisabled}
          title={persistedMutationUnavailableReason}
          className="h-8"
        >
          {isSaving ? (
            <Loader2 className="h-4 w-4 mr-1 animate-spin" />
          ) : (
            <ArrowRightFromLine className="h-4 w-4 mr-1" />
          )}
          {isSaving ? t("common.states.saving") : t("chat.actions.continue")}
        </Button>
      ) : null}
    </div>
  );
};
