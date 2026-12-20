import { ArrowRightFromLine, Copy, Link, Pencil, RefreshCw, Send, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu";
import { ROUTES } from "@/constants";
import { findDecisionInput } from "@/features/chat/decision/decisionMessagePolicy";
import { getSiblingNodes } from "@/features/chat/messages/tree";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { buildChatUrl } from "@/lib/chatUrl";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatTree, Message } from "@/types/chat";
import { copyToClipboard } from "@/utils/clipboard";
import { extractCopyText } from "../components/messageItemUtils";
import { useContinueUnavailableReason } from "../continueAvailability";
import type { MessageActionCommands } from "./MessageActionCommands.types";

type MessageGenerationState = {
  disabled: boolean;
  regenerating: boolean;
  resending: boolean;
  onContinue: () => void;
};

type MenuItemProps = {
  message: Message;
  actions: MessageActionCommands;
  persistedMutationUnavailableReason?: string;
  actionDisabled: boolean;
  generation: MessageGenerationState;
};

export const hasMessageMenuActions = (
  message: Message,
  onEdit: (() => void) | undefined,
  actions: MessageActionCommands,
): boolean =>
  Boolean(
    message.id &&
      (onEdit ||
        actions.onDeleteMessage ||
        actions.onDeleteMessageWithSiblings ||
        actions.onRegenerate ||
        actions.onContinue ||
        actions.onResendUserMessage ||
        actions.onReuseDecisionInput),
  );

const ContinueMenuItem = ({
  message,
  disabled,
  persistedMutationUnavailableReason,
  onContinue,
}: {
  message: Message;
  disabled: boolean;
  persistedMutationUnavailableReason?: string;
  onContinue: () => void;
}) => {
  const { t } = useTranslation();
  const continueUnavailableReason = useContinueUnavailableReason(message);
  return (
    <DropdownMenuItem
      disabled={disabled || Boolean(continueUnavailableReason)}
      title={persistedMutationUnavailableReason ?? continueUnavailableReason}
      onSelect={onContinue}
    >
      <ArrowRightFromLine />
      {t("chat.actions.continue")}
    </DropdownMenuItem>
  );
};

export const MessageGenerationItems = ({
  message,
  actions,
  persistedMutationUnavailableReason,
  actionDisabled,
  generation,
}: MenuItemProps) => {
  const { t } = useTranslation();
  const decisionInput = findDecisionInput(message);

  return (
    <>
      {decisionInput && actions.onReuseDecisionInput ? (
        <DropdownMenuItem
          disabled={generation.disabled}
          title={persistedMutationUnavailableReason}
          onSelect={() => actions.onReuseDecisionInput?.(message)}
        >
          <Pencil />
          {t("chat.decision.reuse")}
        </DropdownMenuItem>
      ) : null}
      {message.role === MESSAGE_ROLE.ASSISTANT && actions.onRegenerate ? (
        <DropdownMenuItem
          disabled={generation.disabled || generation.regenerating}
          title={persistedMutationUnavailableReason}
          onSelect={() => {
            if (message.id) void Promise.resolve(actions.onRegenerate?.(message.id)).catch(() => undefined);
          }}
        >
          <RefreshCw />
          {generation.regenerating ? t("chat.actions.regenerating") : t("chat.actions.regenerate")}
        </DropdownMenuItem>
      ) : null}
      {message.role === MESSAGE_ROLE.ASSISTANT && actions.onContinue ? (
        <ContinueMenuItem
          message={message}
          disabled={generation.disabled}
          persistedMutationUnavailableReason={persistedMutationUnavailableReason}
          onContinue={generation.onContinue}
        />
      ) : null}
      {message.role === MESSAGE_ROLE.USER && actions.onResendUserMessage ? (
        <DropdownMenuItem
          disabled={actionDisabled || generation.resending}
          title={persistedMutationUnavailableReason}
          onSelect={() => {
            if (message.id) void Promise.resolve(actions.onResendUserMessage?.(message.id)).catch(() => undefined);
          }}
        >
          <Send />
          {generation.resending ? t("chat.actions.resending") : t("chat.actions.resend")}
        </DropdownMenuItem>
      ) : null}
    </>
  );
};

export const MessageUtilityItems = ({
  message,
  actions,
  actionDisabled,
}: Pick<MenuItemProps, "message" | "actions"> & {
  actionDisabled: boolean;
}) => {
  const { t } = useTranslation();
  const { id: sessionId } = useParams();
  const { handleSuccess, handleError } = useApiErrorHandler("chat");

  const handleCopyLink = async () => {
    if (!sessionId || !message.id) return;
    const url = `${window.location.origin}${buildChatUrl({ basePath: `${ROUTES.CHAT}/${sessionId}`, messageId: message.id })}`;
    try {
      await copyToClipboard(url);
      handleSuccess(t("chat.actions.copyLinkSuccess"));
    } catch (error) {
      handleError(error, "Failed to copy link");
    }
  };

  return (
    <>
      <DropdownMenuItem disabled={actionDisabled} onSelect={() => void actions.onCopyMessage(extractCopyText(message))}>
        <Copy />
        {t("chat.actions.copy")}
      </DropdownMenuItem>
      {sessionId ? (
        <DropdownMenuItem disabled={actionDisabled} onSelect={() => void handleCopyLink()}>
          <Link />
          {t("chat.actions.copyLink")}
        </DropdownMenuItem>
      ) : null}
    </>
  );
};

export const MessageDeleteItems = ({
  message,
  actions,
  persistedMutationUnavailableReason,
  chatTree,
  setDeleteMode,
}: Pick<MenuItemProps, "message" | "actions" | "persistedMutationUnavailableReason"> & {
  chatTree: ChatTree;
  setDeleteMode: (mode: "branch" | "all-branches") => void;
}) => {
  const { t } = useTranslation();
  const hasSiblings = message.id ? getSiblingNodes(chatTree, message.id).length > 1 : false;

  return (
    <>
      {actions.onDeleteMessage ? (
        <DropdownMenuItem
          className="text-destructive focus:text-destructive"
          disabled={Boolean(persistedMutationUnavailableReason)}
          title={persistedMutationUnavailableReason}
          onSelect={(event) => {
            event.preventDefault();
            setDeleteMode("branch");
          }}
        >
          <Trash2 />
          {t("chat.actions.deleteBranch")}
        </DropdownMenuItem>
      ) : null}
      {actions.onDeleteMessageWithSiblings ? (
        <DropdownMenuItem
          className="text-destructive focus:text-destructive"
          disabled={!hasSiblings || Boolean(persistedMutationUnavailableReason)}
          title={persistedMutationUnavailableReason}
          onSelect={(event) => {
            event.preventDefault();
            setDeleteMode("all-branches");
          }}
        >
          <Trash2 />
          {t("chat.actions.deleteAllBranches")}
        </DropdownMenuItem>
      ) : null}
    </>
  );
};
