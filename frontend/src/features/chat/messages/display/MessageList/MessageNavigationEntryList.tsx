import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { MessageNavigationRow } from "@/features/chat/messages/navigation/MessageNavigationRow";
import { getMessagePosition } from "@/features/chat/messages/navigation/messageNavigation";
import { getOutlineEntries } from "@/features/chat/messages/tree/selectors";
import { getSiblingNodes } from "@/features/chat/messages/tree/selectors/navigation";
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

type MessageNavigationEntryListProps = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  /**
   * Per-row visible-range overlap, 0..1. The snapshot's start/end rows carry
   * their actual pixel overlap with the main viewport; every row strictly
   * between them is fully covered and reports 1.
   */
  visibleRangeCoverageByMessage?: Map<MessageId, number> | null;
  registerAnchorRow?: (messageId: MessageId) => (node: HTMLElement | null) => void;
  onJumpToMessage: (messageId: MessageId) => void;
  emptyLabel: string;
};

const INDICATOR_GAP_OVERFLOW_REM = 0.125;

type VisibleRangeIndicatorStyle = {
  coverage: number;
  /** Inline top/bottom/height so the bar overflows into the row gap only on edges shared with a covered neighbor. */
  style: { top: string; bottom: string; height: string };
};

const getVisibleRangeIndicatorStyle = (
  coverageByMessage: Map<MessageId, number> | null | undefined,
  messageId: MessageId,
  previousMessageId: MessageId | undefined,
  nextMessageId: MessageId | undefined,
): VisibleRangeIndicatorStyle | null => {
  const coverage = coverageByMessage?.get(messageId) ?? 0;
  if (coverage <= 0) return null;

  const previousCoverage = previousMessageId ? (coverageByMessage?.get(previousMessageId) ?? 0) : 0;
  const nextCoverage = nextMessageId ? (coverageByMessage?.get(nextMessageId) ?? 0) : 0;
  const overflowsTop = previousCoverage > 0;
  const overflowsBottom = nextCoverage > 0;
  // The row clipped at the range's top edge (no covered predecessor) only
  // has its bottom portion visible in the main viewport, so the bar is
  // anchored to the bottom and shrinks from the top; the row clipped at the
  // bottom edge is the mirror image. A row only overflows into the gap on a
  // side that has a covered neighbor, so consecutive bars stay flush with
  // no visible seam.
  const anchorsBottom = !overflowsTop && overflowsBottom;
  const topOverflowRem = overflowsTop ? INDICATOR_GAP_OVERFLOW_REM : 0;
  const bottomOverflowRem = overflowsBottom ? INDICATOR_GAP_OVERFLOW_REM : 0;
  const heightExpr = `calc(${coverage * 100}% + ${topOverflowRem + bottomOverflowRem}rem)`;

  return {
    coverage,
    style: anchorsBottom
      ? { top: "auto", bottom: `-${bottomOverflowRem}rem`, height: heightExpr }
      : { top: `-${topOverflowRem}rem`, bottom: "auto", height: heightExpr },
  };
};

const getRoleLabel = (role: MessageRole, translate: (key: string) => string): string => {
  if (role === MESSAGE_ROLE.USER) return translate("chat.roles.user");
  if (role === MESSAGE_ROLE.ASSISTANT) return translate("chat.roles.assistant");
  if (role === MESSAGE_ROLE.SYSTEM) return translate("chat.roles.system");
  return role;
};

export const MessageNavigationEntryList = ({
  messages,
  chatTree,
  activeMessageId,
  visibleRangeCoverageByMessage = null,
  registerAnchorRow,
  onJumpToMessage,
  emptyLabel,
}: MessageNavigationEntryListProps) => {
  const { t } = useTranslation();
  const outlineEntries = useMemo(() => getOutlineEntries(chatTree, activeMessageId), [chatTree, activeMessageId]);
  const messageById = useMemo(() => new Map(messages.map((message) => [message.id, message])), [messages]);

  const rows = outlineEntries
    .map((entry, index) => {
      const message = messageById.get(entry.messageId);
      if (!message) return null;
      const siblingNodes = getSiblingNodes(chatTree, entry.messageId);
      const siblingIndex = siblingNodes.findIndex((node) => node.message.id === entry.messageId);
      return {
        messageId: entry.messageId,
        message,
        position: getMessagePosition(index),
        siblingPosition: siblingIndex + 1,
        siblingCount: entry.siblingCount,
      };
    })
    .filter(
      (
        row,
      ): row is {
        messageId: MessageId;
        message: Message;
        position: number;
        siblingPosition: number;
        siblingCount: number;
      } => row !== null,
    );

  if (rows.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
        {emptyLabel}
      </div>
    );
  }

  return (
    <ul className="space-y-1" data-testid="message-list-minimap-list">
      {rows.map(({ messageId, message, position, siblingPosition, siblingCount }, index) => {
        const roleLabel = getRoleLabel(message.role, t);
        const rowLabel = t("chat.parameters.outline.rowLabel", { position });
        const isActiveMessageRow = messageId === activeMessageId;
        const visibleRangeIndicator = getVisibleRangeIndicatorStyle(
          visibleRangeCoverageByMessage,
          messageId,
          rows[index - 1]?.messageId,
          rows[index + 1]?.messageId,
        );

        return (
          <MessageNavigationRow
            key={messageId}
            content={{ role: message.role, roleLabel, preview: truncatePreview(extractDisplayText(message)) }}
            isCurrent={isActiveMessageRow}
            visibleRangeIndicator={
              visibleRangeIndicator && {
                testSelector: "message-list-minimap-visible-range-indicator",
                style: visibleRangeIndicator.style,
                coverage: visibleRangeIndicator.coverage,
              }
            }
            buttonRef={registerAnchorRow?.(messageId)}
            slots={{
              leading: (
                <span className="shrink-0 text-[11px] font-semibold text-muted-foreground">
                  #{formatNumber(position)}
                </span>
              ),
              trailing: (
                <span
                  className="flex w-10 shrink-0 justify-end text-[11px] text-muted-foreground"
                  role="img"
                  aria-hidden={siblingCount <= 1}
                  aria-label={
                    siblingCount > 1
                      ? t("chat.parameters.outline.branchPosition", { position: siblingPosition, count: siblingCount })
                      : undefined
                  }
                  title={
                    siblingCount > 1
                      ? t("chat.parameters.outline.branchPosition", { position: siblingPosition, count: siblingCount })
                      : undefined
                  }
                >
                  {siblingCount > 1 ? `${formatNumber(siblingPosition)}/${formatNumber(siblingCount)}` : null}
                </span>
              ),
            }}
            ariaLabel={`${rowLabel} - ${roleLabel}`}
            onSelect={() => onJumpToMessage(messageId)}
          />
        );
      })}
    </ul>
  );
};
