import { MoreHorizontal, Pencil } from "lucide-react";
import { lazy, Suspense, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useModalActivity } from "@/components/ui/modal-activity";
import type { ContinueMessageCommand } from "../editing";
import type { MessageActionAvailability, MessageActionBarContext } from "./MessageActionBar";
import type { MessageActionCommands, MessageActivityIds } from "./MessageActionCommands.types";
import {
  hasMessageMenuActions,
  MessageDeleteItems,
  MessageGenerationItems,
  MessageUtilityItems,
} from "./MessageActionMenuItems";

const DeleteMessageDialog = lazy(() =>
  import("@/features/chat/components/DeleteMessageDialog").then((m) => ({ default: m.DeleteMessageDialog })),
);

interface MessageActionMenuProps {
  context: MessageActionBarContext;
  isLoading?: boolean;
  activity?: Partial<MessageActivityIds>;
  availability: MessageActionAvailability;
  actions?: MessageActionCommands;
  onEdit?: () => void;
  onOpenChange?: (open: boolean) => void;
}

/**
 * Shared contextual surface for message commands.
 *
 * The trigger is always reachable. Fine-pointer layouts also expose the
 * frequent commands in the adjacent action region, while coarse-pointer
 * layouts use this menu as their single message-action entry point.
 */
export const MessageActionMenu = ({
  context,
  isLoading,
  activity,
  availability,
  actions,
  onEdit,
  onOpenChange,
}: MessageActionMenuProps) => {
  const { message, chatTree } = context;
  const { isDisabled, persistedMutationUnavailableReason } = availability;
  const { t } = useTranslation();
  const { isModalActive } = useModalActivity();
  const [deleteMode, setDeleteMode] = useState<"branch" | "all-branches" | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const shouldSkipCloseAutoFocusRef = useRef(false);

  const isStreaming = message.isStreaming || activity?.streamingMessageId === message.id;
  const actionDisabled = isDisabled || Boolean(isLoading) || Boolean(isStreaming);
  const persistedActionDisabled = actionDisabled || Boolean(persistedMutationUnavailableReason);
  const generationDisabled = persistedActionDisabled || isModalActive;
  const hasMessageId = Boolean(message.id);
  const isRegenerating = message.id && activity?.regeneratingMessageId === message.id;
  const isResending = message.id && activity?.resendingMessageId === message.id;
  const resolvedActions: MessageActionCommands = {
    onCopyMessage: actions?.onCopyMessage ?? (async () => undefined),
    ...actions,
  };

  if (!hasMessageMenuActions(message, onEdit, resolvedActions)) {
    return null;
  }

  const handleConfirmDelete = async () => {
    if (!message.id || persistedMutationUnavailableReason) return;
    try {
      setIsDeleting(true);
      if (deleteMode === "branch") {
        await resolvedActions.onDeleteMessage?.(message.id);
      } else if (deleteMode === "all-branches") {
        await resolvedActions.onDeleteMessageWithSiblings?.(message.id);
      }
      setDeleteMode(null);
    } finally {
      setIsDeleting(false);
    }
  };

  const handleContinue = () => {
    if (!message.id || !resolvedActions.onContinue) return;
    const command: ContinueMessageCommand = { messageId: message.id, signal: new AbortController().signal };
    void Promise.resolve(resolvedActions.onContinue(command)).catch(() => undefined);
  };

  return (
    <>
      <DropdownMenu onOpenChange={onOpenChange}>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="contextual-action-fine contextual-menu-trigger touch-target rounded-l-none rounded-r-[calc(0.375rem-1px)]"
            disabled={persistedActionDisabled || !hasMessageId}
            aria-label={t("common.labels.actions")}
            title={persistedMutationUnavailableReason ?? t("common.labels.actions")}
          >
            <MoreHorizontal className="h-3 w-3" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="end"
          onCloseAutoFocus={(event) => {
            if (shouldSkipCloseAutoFocusRef.current) {
              event.preventDefault();
              shouldSkipCloseAutoFocusRef.current = false;
            }
          }}
        >
          {onEdit && (
            <DropdownMenuItem
              disabled={Boolean(persistedMutationUnavailableReason)}
              title={persistedMutationUnavailableReason}
              onSelect={() => {
                shouldSkipCloseAutoFocusRef.current = true;
                onEdit();
              }}
            >
              <Pencil />
              {t("chat.actions.edit")}
            </DropdownMenuItem>
          )}
          <MessageGenerationItems
            message={message}
            actions={resolvedActions}
            persistedMutationUnavailableReason={persistedMutationUnavailableReason}
            actionDisabled={persistedActionDisabled}
            generation={{
              disabled: generationDisabled,
              regenerating: Boolean(isRegenerating),
              resending: Boolean(isResending),
              onContinue: handleContinue,
            }}
          />
          <MessageUtilityItems message={message} actions={resolvedActions} actionDisabled={actionDisabled} />
          <MessageDeleteItems
            message={message}
            actions={resolvedActions}
            persistedMutationUnavailableReason={persistedMutationUnavailableReason}
            chatTree={chatTree}
            setDeleteMode={setDeleteMode}
          />
        </DropdownMenuContent>
      </DropdownMenu>

      <Suspense fallback={null}>
        <DeleteMessageDialog
          open={deleteMode !== null}
          mode={deleteMode ?? "branch"}
          onOpenChange={(open) => {
            if (!isDeleting && !open) setDeleteMode(null);
          }}
          onConfirm={handleConfirmDelete}
          isDeleting={isDeleting}
          persistedMutationUnavailableReason={persistedMutationUnavailableReason}
        />
      </Suspense>
    </>
  );
};
