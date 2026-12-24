import {
  type ReactElement,
  type RefObject,
  type TouchEvent,
  useCallback,
  useEffect,
  useMemo,
  type WheelEvent,
} from "react";
import { useTranslation } from "react-i18next";
import { VList, type VListHandle } from "virtua";
import { cn } from "@/lib/utils";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { extractDisplayText, extractReasoningText } from "../../components/messageItemUtils";
import { StreamingProgressIndicator } from "../../components/StreamingProgressIndicator";
import { MessageListEdgeJumpButtons } from "./MessageListEdgeJumpButtons";
import { MessageListMinimap } from "./MessageListMinimap";
import { EditingOffscreenIndicator, ScrollAutoFollowButton } from "./MessageListViewportControls";
import { ModelLoadingIndicator } from "./ModelLoadingIndicator";
import type { MessageListEdge } from "./useMessageListEdgeNavigation";
import { useVisibleMessageRange, type VisibleMessageRange } from "./useVisibleMessageRange";

type MessageListViewportItems = {
  totalCount: number;
  itemContent: (index: number) => ReactElement;
  remountKey: string;
};
type MessageListViewportStreaming = {
  streamingMessageId: MessageId | string | null;
  modelLoading?: ModelLoadingStreamEvent | null;
  generationProgressMessage: Message | null;
  streamingItemIndex: number;
  pendingLabel: string;
};
type MessageListViewportController = {
  isAutoScrollPaused: boolean;
  onPauseAutoScroll?: () => void;
  onResumeAutoScroll?: () => void;
  onUserScrollIntent?: () => void;
  onScroll: (offset: number) => void;
  vListRef: RefObject<VListHandle | null>;
  editingViewportRef: (node: HTMLElement | null) => void;
  onVisibleMessageRangeChange?: (range: VisibleMessageRange | null) => void;
};

type MessageListViewportEditing = {
  isActive: boolean;
  isVisible: boolean;
  onScrollToEditor: () => void;
};
type MessageListViewportDisplay = {
  isLoading: boolean;
  showGenerationTime: boolean;
  keepGenerationTimeAfterCompletion: boolean;
  className?: string;
};

/** Active-branch navigation data for the desktop scrollbar-gutter popover. */
type MessageListViewportMinimap = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  onJumpToMessage: (messageId: MessageId) => void;
  onScrollToEdge: (edge: MessageListEdge) => void;
  onOpenReady?: (open: (() => void) | null) => void;
};

/** Composes two callback refs onto the same DOM node without dropping either owner. */
const mergeElementRefs =
  (...refs: Array<(node: HTMLElement | null) => void>) =>
  (node: HTMLElement | null) => {
    for (const ref of refs) ref(node);
  };

type MessageListViewportProps = {
  items: MessageListViewportItems;
  streaming: MessageListViewportStreaming;
  controller: MessageListViewportController;
  editing: MessageListViewportEditing;
  display: MessageListViewportDisplay;
  minimap: MessageListViewportMinimap;
  search?: ReactElement | null;
};

const getStreamingReasoningText = (message: Message | null): string => {
  return message ? extractReasoningText(message) : "";
};

/**
 * Handles virtualised scroll container rendering plus shared pending indicator for the message list.
 */
export const MessageListViewport = ({
  items,
  streaming,
  controller,
  editing,
  display,
  minimap,
  search,
}: MessageListViewportProps) => {
  const { t } = useTranslation();
  const generationProgressMessage = streaming.generationProgressMessage;
  const streamingReasoningText = getStreamingReasoningText(generationProgressMessage);
  const modelLoading = streaming.modelLoading;
  const showGenerationOverlay =
    display.showGenerationTime && generationProgressMessage?.role === MESSAGE_ROLE.ASSISTANT;
  const { vListRef, editingViewportRef: controllerEditingViewportRef } = controller;
  const showEditingIndicator = editing.isActive && !editing.isVisible;
  const showOverlay = showGenerationOverlay || showEditingIndicator;
  const itemIndexes = useMemo(() => Array.from({ length: items.totalCount }, (_, i) => i), [items.totalCount]);

  const { visibleMessageRange, handleVisibleRangeScroll, visibleRangeViewportRef } = useVisibleMessageRange(
    minimap.messages,
    vListRef,
    items.remountKey,
  );

  const onVisibleMessageRangeChange = controller.onVisibleMessageRangeChange;
  useEffect(() => {
    onVisibleMessageRangeChange?.(visibleMessageRange);
  }, [onVisibleMessageRangeChange, visibleMessageRange]);

  // Tracker measurement always runs first so useMessageScroll's own
  // unmeasured/non-scrollable early return can never suppress it.
  const onControllerScroll = controller.onScroll;
  const handleScroll = useCallback(
    (offset: number) => {
      handleVisibleRangeScroll();
      onControllerScroll(offset);
    },
    [handleVisibleRangeScroll, onControllerScroll],
  );

  const editingViewportRef = useMemo(
    () => mergeElementRefs(controllerEditingViewportRef, visibleRangeViewportRef),
    [controllerEditingViewportRef, visibleRangeViewportRef],
  );

  const handleWheel = (_event: WheelEvent<HTMLDivElement>) => {
    controller.onUserScrollIntent?.();
  };

  const handleTouchStart = (_event: TouchEvent<HTMLDivElement>) => {
    controller.onUserScrollIntent?.();
  };

  const handleTouchMove = (_event: TouchEvent<HTMLDivElement>) => {
    // Re-arm the evidence during long gestures so the VList offset transition
    // remains attributable to the active touch interaction.
    controller.onUserScrollIntent?.();
  };

  const pendingIndicator =
    display.isLoading && !streaming.streamingMessageId ? (
      <div className="flex gap-2 p-2 md:gap-3 md:p-3 rounded-lg bg-muted md:mr-12" data-testid="message-list-pending">
        <div className="flex-1">
          <div className="flex items-center justify-between mb-1">
            <span className="text-sm font-medium">{streaming.pendingLabel}</span>
          </div>
        </div>
      </div>
    ) : null;

  return (
    <div
      ref={editingViewportRef}
      className={cn("relative flex-1 min-h-0", display.className)}
      data-testid="message-list-viewport"
      onWheel={handleWheel}
      onTouchStart={handleTouchStart}
      onTouchMove={handleTouchMove}
    >
      {/* key=items.remountKey: data (itemIndexes) is a fixed-length [0, 1, ...] range, so
          virtua only sees index positions, never which message occupies them. On a branch
          switch the messages at those indexes are swapped for different-identity messages
          (see MessageList.tsx's branchEntryId), which can leave virtua's per-item height
          cache stuck reporting an item as unmeasured/hidden. Changing the key forces a clean
          remount when that happens. */}
      <VList
        key={items.remountKey}
        ref={vListRef}
        data={itemIndexes}
        className="h-full px-2 md:px-4"
        data-testid="message-list-scroll-owner"
        data-scroll-owner="message-list"
        style={{ overflowAnchor: "none" }}
        onScroll={handleScroll}
      >
        {(_index, i) => (
          <div
            key={i}
            className={cn("pb-3 md:pb-4 min-w-0", i === 0 && "pt-10")}
            data-streaming={i === streaming.streamingItemIndex ? "true" : undefined}
          >
            {items.itemContent(i)}
          </div>
        )}
      </VList>
      {search}
      {pendingIndicator}
      {modelLoading && <ModelLoadingIndicator event={modelLoading} />}
      <MessageListMinimap
        messages={minimap.messages}
        chatTree={minimap.chatTree}
        activeMessageId={minimap.activeMessageId}
        visibleMessageRange={visibleMessageRange}
        onJumpToMessage={minimap.onJumpToMessage}
        onScrollToEdge={minimap.onScrollToEdge}
        onOpenReady={minimap.onOpenReady}
      />
      {items.totalCount > 0 && <MessageListEdgeJumpButtons onScrollToEdge={minimap.onScrollToEdge} />}
      {showOverlay && (
        <div
          className="absolute bottom-3 right-3 z-20 max-w-[calc(100%-1.5rem)] flex flex-wrap items-center justify-end gap-1.5"
          data-testid="message-list-overlay"
        >
          {showGenerationOverlay && (
            <>
              <div className="pointer-events-none">
                <StreamingProgressIndicator
                  content={extractDisplayText(generationProgressMessage)}
                  reasoningText={streamingReasoningText}
                  isStreaming={Boolean(generationProgressMessage.isStreaming)}
                  message={generationProgressMessage}
                  showAfterCompletion={display.keepGenerationTimeAfterCompletion}
                />
              </div>
              <div className="pointer-events-auto flex items-center gap-1 rounded-md bg-background/95 p-1">
                <ScrollAutoFollowButton
                  isAutoScrollPaused={controller.isAutoScrollPaused}
                  onPauseAutoScroll={controller.onPauseAutoScroll}
                  onResumeAutoScroll={controller.onResumeAutoScroll}
                  t={t}
                />
              </div>
            </>
          )}
          {showEditingIndicator && <EditingOffscreenIndicator onScrollToEditor={editing.onScrollToEditor} t={t} />}
        </div>
      )}
    </div>
  );
};
