import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ContinueMessageCommand } from "@/features/chat/messages/editing";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { MESSAGE_FINISH_NOTICE, type MessageFinishNotice as MessageFinishNoticeKind } from "./messageFinishNotice";
import { extractDisplayText } from "./messageItemUtils";

const noticeText = (notice: MessageFinishNoticeKind, t: (key: string) => string): string => {
  switch (notice) {
    case MESSAGE_FINISH_NOTICE.LENGTH:
      return t("chat.finishNotice.length");
    case MESSAGE_FINISH_NOTICE.CONTENT_FILTER:
      return t("chat.finishNotice.contentFilter");
    case MESSAGE_FINISH_NOTICE.EMPTY:
      return t("chat.finishNotice.empty");
    case MESSAGE_FINISH_NOTICE.FAILED:
      return t("chat.finishNotice.failed");
  }
};

interface MessageFinishNoticeProps {
  notice: MessageFinishNoticeKind;
  message: Message;
  /** Existing regenerate command; offered as a retry for a failed generation. */
  onRegenerate?: (messageId: MessageId) => void | Promise<void>;
  /** No generation may start, for retry and continue alike. */
  generationBlocked: boolean;
  generationBlockedReason?: string;
  /** Existing continue command; offered for a token-limit cut-off and for a failure after some answer text. */
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  /** Why this message in particular cannot be continued. */
  continueUnavailableReason?: string;
}

/** Subdued notice row under a finished assistant message that did not complete normally. */
export const MessageFinishNotice = ({
  notice,
  message,
  onRegenerate,
  generationBlocked,
  generationBlockedReason,
  onContinue,
  continueUnavailableReason,
}: MessageFinishNoticeProps) => {
  const { t } = useTranslation();
  const messageId = message.id;
  const hasAnswerText = extractDisplayText(message).trim().length > 0;
  const isFailed = notice === MESSAGE_FINISH_NOTICE.FAILED;
  const canRetry = isFailed && onRegenerate !== undefined && Boolean(messageId);
  const isResumable = notice === MESSAGE_FINISH_NOTICE.LENGTH || (isFailed && hasAnswerText);
  const canContinue = isResumable && onContinue !== undefined && Boolean(messageId);

  return (
    <div
      role="status"
      data-testid="message-finish-notice"
      className="mt-2 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"
    >
      <span>{noticeText(notice, t)}</span>
      {canRetry && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-xs"
          disabled={generationBlocked}
          title={generationBlockedReason}
          onClick={() => {
            if (!messageId) return;
            void Promise.resolve(onRegenerate(messageId)).catch(() => undefined);
          }}
        >
          {t("chat.finishNotice.retry")}
        </Button>
      )}
      {canContinue && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-xs"
          disabled={generationBlocked || Boolean(continueUnavailableReason)}
          title={generationBlockedReason ?? continueUnavailableReason}
          onClick={() => {
            if (!messageId) return;
            void Promise.resolve(onContinue({ messageId, signal: new AbortController().signal })).catch(
              () => undefined,
            );
          }}
        >
          {t("chat.finishNotice.continue")}
        </Button>
      )}
    </div>
  );
};
