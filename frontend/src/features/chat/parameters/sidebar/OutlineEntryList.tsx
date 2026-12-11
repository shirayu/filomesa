import { GitBranch } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { getMessagePosition } from "@/features/chat/messages/navigation/messageNavigation";
import { getOutlineEntries } from "@/features/chat/messages/tree/selectors";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { formatNumber } from "@/utils/formatNumber";

const PREVIEW_MAX_CHARS = 60;

const truncatePreview = (text: string): string => {
  const trimmed = text.trim();
  if (trimmed.length <= PREVIEW_MAX_CHARS) return trimmed;
  return `${trimmed.slice(0, PREVIEW_MAX_CHARS)}...`;
};

type OutlineEntryListProps = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  onJumpToMessage: (messageId: MessageId) => void;
  listAttribute: string;
  emptyLabel: string;
  className?: string;
};

export const OutlineEntryList = ({
  messages,
  chatTree,
  activeMessageId,
  onJumpToMessage,
  listAttribute,
  emptyLabel,
  className,
}: OutlineEntryListProps) => {
  const { t } = useTranslation();
  const outlineEntries = useMemo(() => getOutlineEntries(chatTree, activeMessageId), [chatTree, activeMessageId]);
  const messageById = useMemo(() => new Map(messages.map((message) => [message.id, message])), [messages]);

  const getRoleLabel = (role: MessageRole) => {
    if (role === MESSAGE_ROLE.USER) return t("chat.roles.user");
    if (role === MESSAGE_ROLE.ASSISTANT) return t("chat.roles.assistant");
    if (role === MESSAGE_ROLE.SYSTEM) return t("chat.roles.system");
    return role;
  };

  const rows = outlineEntries
    .map((entry, index) => {
      const message = messageById.get(entry.messageId);
      if (!message) return null;
      return {
        messageId: entry.messageId,
        message,
        position: getMessagePosition(index),
        siblingCount: entry.siblingCount,
      };
    })
    .filter(
      (row): row is { messageId: MessageId; message: Message; position: number; siblingCount: number } => row !== null,
    );

  if (rows.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
        {emptyLabel}
      </div>
    );
  }

  return (
    <ul className={className ?? "space-y-1"} data-testid={listAttribute}>
      {rows.map(({ messageId, message, position, siblingCount }) => (
        <li key={messageId}>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-auto w-full justify-start gap-2 whitespace-normal py-1.5 text-left"
            aria-label={t("chat.parameters.outline.rowLabel", { position })}
            onClick={() => onJumpToMessage(messageId)}
          >
            <span className="shrink-0 text-[11px] font-semibold text-muted-foreground">#{position}</span>
            <span className="shrink-0 text-[11px] font-semibold uppercase text-muted-foreground">
              {getRoleLabel(message.role)}
            </span>
            <span className="min-w-0 flex-1 truncate text-xs">{truncatePreview(extractDisplayText(message))}</span>
            {siblingCount > 1 ? (
              <span
                className="flex shrink-0 items-center gap-1 text-[11px] text-muted-foreground"
                role="img"
                aria-label={t("chat.parameters.outline.branchPoint", { count: siblingCount })}
                title={t("chat.parameters.outline.branchPoint", { count: siblingCount })}
              >
                <GitBranch className="h-3 w-3" />
                {formatNumber(siblingCount)}
              </span>
            ) : null}
          </Button>
        </li>
      ))}
    </ul>
  );
};
