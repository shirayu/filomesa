import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ContinueMessageCommand } from "@/features/chat/messages/editing";
import type { MessageId } from "@/types/semantic-types.gen";
import { MESSAGE_FINISH_NOTICE, type MessageFinishNotice as MessageFinishNoticeKind } from "./messageFinishNotice";

const noticeText = (notice: MessageFinishNoticeKind, t: (key: string) => string): string => {
  switch (notice) {
    case MESSAGE_FINISH_NOTICE.LENGTH:
      return t("chat.finishNotice.length");
    case MESSAGE_FINISH_NOTICE.CONTENT_FILTER:
      return t("chat.finishNotice.contentFilter");
    case MESSAGE_FINISH_NOTICE.EMPTY:
      return t("chat.finishNotice.empty");
  }
};

interface MessageFinishNoticeProps {
  notice: MessageFinishNoticeKind;
  messageId: MessageId | null | undefined;
  /** Existing continue command; offered only for a token-limit cut-off. */
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  continueDisabled: boolean;
  continueDisabledReason?: string;
}

/** Subdued notice row under a finished assistant message that did not complete normally. */
export const MessageFinishNotice = ({
  notice,
  messageId,
  onContinue,
  continueDisabled,
  continueDisabledReason,
}: MessageFinishNoticeProps) => {
  const { t } = useTranslation();
  const canContinue = notice === MESSAGE_FINISH_NOTICE.LENGTH && onContinue !== undefined && Boolean(messageId);

  return (
    <div
      role="status"
      data-testid="message-finish-notice"
      className="mt-2 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"
    >
      <span>{noticeText(notice, t)}</span>
      {canContinue && (
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto p-0 text-xs"
          disabled={continueDisabled}
          title={continueDisabledReason}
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
