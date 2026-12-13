import { ArrowDownToLine, ArrowUpToLine } from "lucide-react";
import { type FocusEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverTrigger } from "@/components/ui/popover";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { MessageNavigationPopoverContent } from "@/features/chat/messages/navigation/MessageNavigationPopoverContent";
import { getOutlineEntries } from "@/features/chat/messages/tree/selectors";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { MessageNavigationEntryList } from "./MessageNavigationEntryList";
import type { MessageListEdge } from "./useMessageListEdgeNavigation";
import { useMessageListMinimapHover } from "./useMessageListMinimapHover";
import { useMinimapVisibleRangeSnapshot } from "./useMinimapVisibleRangeSnapshot";
import type { VisibleMessageRange } from "./useVisibleMessageRange";

const CLOSE_DELAY_MS = 150;
type HoverSurface = "trigger" | "content";

type MessageListMinimapProps = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  visibleMessageRange?: VisibleMessageRange | null;
  onJumpToMessage: (messageId: MessageId) => void;
  onScrollToEdge: (edge: MessageListEdge) => void;
  onOpenReady?: (open: (() => void) | null) => void;
};

const EdgeJumpButton = ({
  edge,
  label,
  onScrollToEdge,
}: {
  edge: MessageListEdge;
  label: string;
  onScrollToEdge: (edge: MessageListEdge) => void;
}) => (
  <Button
    type="button"
    variant="ghost"
    size="icon-sm"
    title={label}
    aria-label={label}
    onClick={() => onScrollToEdge(edge)}
  >
    {edge === "first" ? <ArrowUpToLine className="h-3.5 w-3.5" /> : <ArrowDownToLine className="h-3.5 w-3.5" />}
  </Button>
);

/**
 * Desktop-only message navigation surface. The non-blocking anchor occupies the
 * scrollbar gutter and opens a bounded, chronological list of the active branch.
 */
export const MessageListMinimap = ({
  messages,
  chatTree,
  activeMessageId,
  visibleMessageRange = null,
  onJumpToMessage,
  onScrollToEdge,
  onOpenReady,
}: MessageListMinimapProps) => {
  const { t } = useTranslation();
  const isDesktop = useMediaQuery(MEDIA_QUERIES.md);
  const [open, setOpen] = useState(false);
  const closeTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scrollbarInsideRef = useRef(false);
  const contentInsideRef = useRef(false);
  const pointerInteractionRef = useRef(false);
  const triggerFocusedRef = useRef(false);
  const contentFocusedRef = useRef(false);
  const preventCloseFocusRestoreRef = useRef(false);
  const minimapRef = useRef<HTMLDivElement>(null);
  const [pointerAlignOffset, setPointerAlignOffset] = useState(0);

  const outlineEntries = useMemo(() => getOutlineEntries(chatTree, activeMessageId), [chatTree, activeMessageId]);
  const outlineCount = outlineEntries.length;

  const { visibleRangeCoverageByMessage, registerAnchorRow } = useMinimapVisibleRangeSnapshot(
    open,
    visibleMessageRange,
    outlineEntries,
  );

  const clearCloseTimeout = useCallback(() => {
    if (closeTimeoutRef.current === null) return;
    clearTimeout(closeTimeoutRef.current);
    closeTimeoutRef.current = null;
  }, []);

  useEffect(() => clearCloseTimeout, [clearCloseTimeout]);

  const closeIfOutside = useCallback(() => {
    closeTimeoutRef.current = null;
    const pointerOutside = !scrollbarInsideRef.current && !contentInsideRef.current;
    const focusOutside = !triggerFocusedRef.current && !contentFocusedRef.current;
    if (pointerInteractionRef.current ? pointerOutside : focusOutside) {
      preventCloseFocusRestoreRef.current = true;
      setOpen(false);
      pointerInteractionRef.current = false;
    }
  }, []);

  const scheduleClose = useCallback(() => {
    clearCloseTimeout();
    // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
    closeTimeoutRef.current = setTimeout(closeIfOutside, CLOSE_DELAY_MS);
  }, [clearCloseTimeout, closeIfOutside]);

  const { handleContentPointerEnter, handleContentPointerLeave, isOverScrollbar, openPopover } =
    useMessageListMinimapHover({
      isDesktop,
      minimapRef,
      scrollbarInsideRef,
      contentInsideRef,
      pointerInteractionRef,
      setOpen,
      setPointerAlignOffset,
      clearCloseTimeout,
      scheduleClose,
    });

  useEffect(() => {
    onOpenReady?.(openPopover);
    return () => onOpenReady?.(null);
  }, [onOpenReady, openPopover]);

  const markFocus = useCallback(
    (surface: HoverSurface, focused: boolean) => {
      if (surface === "trigger" && focused && preventCloseFocusRestoreRef.current) {
        preventCloseFocusRestoreRef.current = false;
        triggerFocusedRef.current = true;
        return;
      }

      if (surface === "trigger") triggerFocusedRef.current = focused;
      else contentFocusedRef.current = focused;

      if (focused) {
        clearCloseTimeout();
        setOpen(true);
      } else {
        scheduleClose();
      }
    },
    [clearCloseTimeout, scheduleClose],
  );

  const handleFocus = (surface: HoverSurface) => (_event: FocusEvent<HTMLElement>) => {
    markFocus(surface, true);
  };

  const handleBlur = (surface: HoverSurface) => (_event: FocusEvent<HTMLElement>) => {
    markFocus(surface, false);
  };

  const handleJumpToMessage = (messageId: MessageId) => {
    clearCloseTimeout();
    preventCloseFocusRestoreRef.current = true;
    setOpen(false);
    onJumpToMessage(messageId);
  };

  const handleScrollToEdge = (edge: MessageListEdge) => {
    clearCloseTimeout();
    preventCloseFocusRestoreRef.current = true;
    setOpen(false);
    onScrollToEdge(edge);
  };

  const handleOpenAutoFocus = (event: Event) => {
    if (pointerInteractionRef.current) event.preventDefault();
  };

  const handleCloseAutoFocus = (event: Event) => {
    if (!preventCloseFocusRestoreRef.current) return;
    event.preventDefault();
    preventCloseFocusRestoreRef.current = false;
  };

  if (!isDesktop || outlineCount < 2) return null;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <div
        ref={minimapRef}
        className="pointer-events-none absolute bottom-2 right-1 top-2 z-10 flex w-3 items-stretch"
        data-testid="message-list-minimap"
      >
        <PopoverTrigger asChild>
          <button
            type="button"
            className="pointer-events-none h-full w-full rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
            aria-label={t("chat.messageNavigation.popoverLabel")}
            aria-haspopup="dialog"
            data-testid="message-list-minimap-trigger"
            onClick={openPopover}
            onFocus={handleFocus("trigger")}
            onBlur={handleBlur("trigger")}
          />
        </PopoverTrigger>
      </div>
      <MessageNavigationPopoverContent
        side="left"
        align="start"
        alignOffset={pointerAlignOffset}
        data-testid="message-list-minimap-popover"
        navigationTitle={
          <div className="flex items-center justify-between gap-2">
            <span>{t("chat.messageNavigation.popoverTitle")}</span>
            <div className="flex items-center gap-0.5">
              <EdgeJumpButton
                edge="first"
                label={t("chat.messageNavigation.jumpToTop")}
                onScrollToEdge={handleScrollToEdge}
              />
              <EdgeJumpButton
                edge="last"
                label={t("chat.messageNavigation.jumpToBottom")}
                onScrollToEdge={handleScrollToEdge}
              />
            </div>
          </div>
        }
        onPointerDownOutside={(event) => {
          const originalEvent = event.detail.originalEvent;
          if (isOverScrollbar(originalEvent.clientX, originalEvent.clientY)) event.preventDefault();
        }}
        onOpenAutoFocus={handleOpenAutoFocus}
        onCloseAutoFocus={handleCloseAutoFocus}
        onPointerEnter={handleContentPointerEnter}
        onPointerLeave={handleContentPointerLeave}
        onFocus={handleFocus("content")}
        onBlur={handleBlur("content")}
      >
        <div className="max-h-[min(70vh,32rem)] overflow-y-auto pr-1" data-testid="message-list-minimap-list-owner">
          <MessageNavigationEntryList
            messages={messages}
            chatTree={chatTree}
            activeMessageId={activeMessageId}
            visibleRangeCoverageByMessage={visibleRangeCoverageByMessage}
            registerAnchorRow={registerAnchorRow}
            onJumpToMessage={handleJumpToMessage}
            emptyLabel={t("chat.parameters.outline.empty")}
          />
        </div>
      </MessageNavigationPopoverContent>
    </Popover>
  );
};
