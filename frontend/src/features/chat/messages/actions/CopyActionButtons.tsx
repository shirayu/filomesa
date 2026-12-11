import { Copy, Link } from "lucide-react";
import { useParams } from "react-router";
import { ROUTES } from "@/constants";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { buildChatUrl } from "@/lib/chatUrl";
import type { MessageId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { ActionButton } from "./ActionButton";

interface CopyButtonProps {
  onCopy: (content: string) => Promise<void>;
  content: string;
  t: (key: string) => string;
  isDisabled: boolean;
}

export const CopyButton = ({ onCopy, content, t, isDisabled }: CopyButtonProps) => (
  <span data-testid="message-copy-action" className="contents">
    <ActionButton
      onClick={() => onCopy(content)}
      disabled={isDisabled}
      ariaLabel={t("chat.actions.copy")}
      title={t("chat.actions.copy")}
      icon={<Copy className="h-3 w-3" />}
      alwaysVisibleOnCoarse
    />
  </span>
);

interface CopyLinkButtonProps {
  messageId: MessageId;
  t: (key: string) => string;
  isDisabled: boolean;
}

export const CopyLinkButton = ({ messageId, t, isDisabled }: CopyLinkButtonProps) => {
  const { id: sessionId } = useParams();
  const { handleSuccess, handleError } = useApiErrorHandler("chat");

  if (!sessionId) {
    return null;
  }

  const handleClick = async () => {
    const url = `${window.location.origin}${buildChatUrl({ basePath: `${ROUTES.CHAT}/${sessionId}`, messageId })}`;
    try {
      await copyToClipboard(url);
      handleSuccess(t("chat.actions.copyLinkSuccess"));
    } catch (error) {
      handleError(error, "Failed to copy link");
    }
  };

  return (
    <ActionButton
      onClick={handleClick}
      disabled={isDisabled}
      ariaLabel={t("chat.actions.copyLink")}
      title={t("chat.actions.copyLink")}
      icon={<Link className="h-3 w-3" />}
    />
  );
};
