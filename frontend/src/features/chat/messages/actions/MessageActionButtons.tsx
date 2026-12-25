import { useTranslation } from "react-i18next";
import { useModalActivity } from "@/components/ui/modal-activity";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { extractCopyText } from "../components/messageItemUtils";
import { useContinueUnavailableReason } from "../continueAvailability";
import { CopyButton, CopyLinkButton } from "./CopyActionButtons";
import { ContinueButton, RegenerateButton, ResendButton } from "./GenerationActionButtons";
import type { MessageActionCommands, MessageActivityIds } from "./MessageActionCommands.types";
import { ReuseDecisionInputButton } from "./ReuseDecisionInputButton";

type MessageActionButtonsProps = MessageActivityIds & {
  message: Message;
  isLoading: boolean;
  isDisabled?: boolean;
  persistedMutationUnavailableReason?: string;
  actions: Pick<
    MessageActionCommands,
    "onCopyMessage" | "onRegenerate" | "onContinue" | "onResendUserMessage" | "onReuseDecisionInput"
  >;
};

/**
 * Inline row of primary message actions (copy/resend/regenerate/etc.).
 * Fine-pointer layouts reveal this row from the surrounding contextual action region;
 * coarse-pointer layouts use the same commands from the overflow menu.
 */
export const MessageActionButtons = ({
  message,
  isLoading,
  streamingMessageId,
  regeneratingMessageId,
  resendingMessageId,
  isDisabled: isExternallyDisabled = false,
  persistedMutationUnavailableReason,
  actions,
}: MessageActionButtonsProps) => {
  const { t } = useTranslation();
  const { isModalActive } = useModalActivity();
  const { onCopyMessage, onRegenerate, onContinue, onResendUserMessage, onReuseDecisionInput } = actions;
  const isRegenerating = message.id && regeneratingMessageId === message.id;
  const isResending = message.id && resendingMessageId === message.id;
  const isStreaming = message.isStreaming || streamingMessageId === message.id;
  const isDisabled = isExternallyDisabled || isLoading || isStreaming;
  const isPersistedMutationDisabled = isDisabled || Boolean(persistedMutationUnavailableReason);
  // Scoped narrower than isDisabled: only regenerate/continue (generation
  // starters) are blocked while any Sheet/Dialog/AlertDialog is open (e.g.
  // the text attachment editor), not copy/resend/delete. This follows the
  // app-wide modal-exclusivity contract (see ModalActivityProvider) rather
  // than a signal scoped to just the editor being open.
  const isGenerationBlocked = isPersistedMutationDisabled || isModalActive;

  const continueUnavailableReason = useContinueUnavailableReason(message);

  const handleAction = (handler?: (messageId: MessageId) => void | Promise<void>) => {
    if (!handler || !message.id) {
      return;
    }
    void handler(message.id);
  };

  const showAssistantActions = message.role === MESSAGE_ROLE.ASSISTANT && onRegenerate;
  const showUserActions = message.role === MESSAGE_ROLE.USER && onResendUserMessage;

  return (
    <>
      {showAssistantActions && (
        <>
          <RegenerateButton
            isRegenerating={Boolean(isRegenerating)}
            availability={{ disabled: isGenerationBlocked, reason: persistedMutationUnavailableReason }}
            hasMessageId={Boolean(message.id)}
            onRegenerate={onRegenerate}
            t={t}
            isLoading={isLoading}
            onAction={handleAction}
          />
          {onContinue && (
            <ContinueButton
              availability={{
                disabled: isGenerationBlocked || Boolean(continueUnavailableReason),
                reason: persistedMutationUnavailableReason ?? continueUnavailableReason,
              }}
              hasMessageId={Boolean(message.id)}
              onContinue={onContinue}
              t={t}
              isLoading={isLoading}
              messageId={message.id}
            />
          )}
        </>
      )}

      {showUserActions && (
        <ResendButton
          isResending={Boolean(isResending)}
          availability={{ disabled: isPersistedMutationDisabled, reason: persistedMutationUnavailableReason }}
          hasMessageId={Boolean(message.id)}
          onResend={onResendUserMessage}
          t={t}
          isLoading={isLoading}
          onAction={handleAction}
        />
      )}

      <ReuseDecisionInputButton
        message={message}
        onReuse={onReuseDecisionInput}
        disabled={isGenerationBlocked}
        reason={persistedMutationUnavailableReason}
      />

      <CopyButton onCopy={onCopyMessage} content={extractCopyText(message)} t={t} isDisabled={isDisabled} />
      {message.id && <CopyLinkButton messageId={message.id} t={t} isDisabled={isDisabled} />}
    </>
  );
};
