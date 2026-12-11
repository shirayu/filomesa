import { Send, Square, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { ComposerAttachMenu } from "@/features/chat/components/ComposerAttachMenu";
import { ContextUsageIndicator } from "@/features/chat/components/ContextUsageIndicator";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import {
  GenerationParameterPopover,
  type GenerationParameterPopoverProps,
} from "@/features/chat/components/GenerationParameterPopover";
import {
  ReasoningEffortSelector,
  type ReasoningEffortSelectorProps,
} from "@/features/chat/components/ReasoningEffortSelector";
import { RoleSelector } from "@/features/chat/components/RoleSelector";
import { type ChatAuthoringMode, getChatRoleStyle } from "@/features/chat/shared/roles";
import { cn } from "@/lib/utils";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";

type ChatActionsSend = {
  inputValue: string;
  isLoading: boolean;
  isPreparing?: boolean;
  isSendDisabled?: boolean;
  sendDisabledTitle?: string;
  onSendMessage: () => void;
  onStopMessage: () => void;
  onCancelSendPreparation?: () => void;
};

type ChatActionsAttach = {
  disabled?: boolean;
  isSettingLoading?: boolean;
  attachDisabledTitle?: string;
  onFilesSelected: (files: FileList) => void;
  onOpenMediaLibrary?: () => void;
};

type ChatActionsRole = {
  selectedRole: ChatAuthoringMode;
  onRoleChange: (role: ChatAuthoringMode) => void;
  isSystemRoleDisabled?: boolean;
};

type ChatActionsTransfer = {
  isLoading: boolean;
  isImporting?: boolean;
  onImport?: (file: File) => Promise<void>;
};

type ChatActionsProps = {
  send: ChatActionsSend;
  attach: ChatActionsAttach;
  role: ChatActionsRole;
  transfer: ChatActionsTransfer;
  contextUsage: ContextUsageDisplay;
  reasoning?: ReasoningEffortSelectorProps;
  generation?: GenerationParameterPopoverProps;
};

export const ChatActions = ({
  send,
  attach,
  role,
  transfer,
  contextUsage,
  reasoning,
  generation,
}: ChatActionsProps) => {
  const { t } = useTranslation();
  const sendButtonStyle = getChatRoleStyle(role.selectedRole).sendButton;

  return (
    <div className="flex min-w-0 items-center justify-between gap-1.5">
      <div className="flex min-w-0 shrink items-center gap-1.5">
        <ComposerAttachMenu
          onFilesSelected={attach.onFilesSelected}
          onOpenMediaLibrary={attach.onOpenMediaLibrary}
          attachmentAction={{
            disabled: send.isLoading || attach.disabled,
            disabledTitle: attach.attachDisabledTitle,
            loading: attach.isSettingLoading,
          }}
          importAction={{
            onImport: transfer.onImport,
            importDisabled: transfer.isLoading || transfer.isImporting,
            importing: transfer.isImporting,
          }}
        />
        <RoleSelector
          selectedRole={role.selectedRole}
          onRoleChange={role.onRoleChange}
          disabled={send.isLoading}
          disabledRoles={role.isSystemRoleDisabled ? [MESSAGE_ROLE.SYSTEM] : []}
        />
        <ContextUsageIndicator usage={contextUsage} className="min-w-0 truncate" />
      </div>
      <div className="flex shrink-0 items-center gap-1.5">
        {generation ? <GenerationParameterPopover {...generation} /> : null}
        {reasoning ? <ReasoningEffortSelector {...reasoning} /> : null}
        <div className="ml-1">
          {send.isPreparing ? (
            <Button
              onClick={send.onCancelSendPreparation}
              size="icon-lg"
              title={t("chat.actions.cancelPreparation")}
              aria-label={t("chat.actions.cancelPreparation")}
              data-testid="chat-cancel-preparation-button"
              className="rounded-md"
            >
              <X className="h-5 w-5" />
            </Button>
          ) : send.isLoading ? (
            <Button
              onClick={send.onStopMessage}
              size="icon-lg"
              title={t("chat.actions.stop")}
              className={cn("rounded-md", sendButtonStyle)}
            >
              <Square className="h-5 w-5" />
            </Button>
          ) : (
            <Button
              onClick={send.onSendMessage}
              disabled={send.isSendDisabled ?? !send.inputValue.trim()}
              size="icon-lg"
              title={send.sendDisabledTitle ?? t("chat.actions.send")}
              data-testid="chat-send-button"
              className={cn("rounded-md", sendButtonStyle)}
            >
              <Send className="h-5 w-5" />
            </Button>
          )}
        </div>
      </div>
    </div>
  );
};
