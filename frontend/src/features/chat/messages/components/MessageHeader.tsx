import { ArrowLeft, ArrowRight, GitBranch } from "lucide-react";
import { lazy, memo, Suspense, useLayoutEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { formatNumber } from "@/utils/formatNumber";
import { MessageActionBar, type MessageActionBarProps } from "../actions";
import { BranchToggle } from "../branch";
import {
  type BranchNavigationDirection,
  claimBranchNavigationFocusHandoff,
  requestBranchNavigationFocusHandoff,
} from "../branch/branchNavigationFocusHandoff";
import type { MessageRemoteUpdateAffordance } from "../ChatMessageItem.types";
import type { MessageBranchNavigation } from "../hooks";
import { getRoleHeaderStyle, normalizeId } from "./messageItemUtils";

const MessageDetails = lazy(() => import("../details").then((module) => ({ default: module.MessageDetails })));

type MessageHeaderItem = {
  message: Message;
  position: number;
};

type MessageHeaderProps = {
  item: MessageHeaderItem;
  chatTree: ChatTree;
  branchNavigation: MessageBranchNavigation;
  pendingRemoteUpdate?: MessageRemoteUpdateAffordance;
  onSelectMessage: (messageId: MessageId | null) => void;
  actionBar: Omit<MessageActionBarProps, "context" | "onEdit">;
  /** Absent for messages that must not enter generic text editing (Decision cards). */
  onStartEdit?: (message: Message) => void;
};

export const MessageHeader = memo(
  ({
    item,
    chatTree,
    branchNavigation,
    pendingRemoteUpdate,
    onSelectMessage,
    actionBar,
    onStartEdit,
  }: MessageHeaderProps) => {
    const { message, position } = item;
    const { t } = useTranslation();
    const messageId = normalizeId(message.id);
    const { previousSiblingNode, nextSiblingNode, siblingPosition, onSelectNode } = branchNavigation;
    const siblingPositionLabel = siblingPosition
      ? t("chat.messageNavigation.position", {
          current: siblingPosition.current,
          total: siblingPosition.total,
        })
      : null;
    const previousButtonRef = useRef<HTMLButtonElement>(null);
    const nextButtonRef = useRef<HTMLButtonElement>(null);

    // A branch switch remounts this header; reclaim focus so the header stays
    // revealed (focus-within) and the same button can be pressed repeatedly.
    // biome-ignore lint/correctness/useExhaustiveDependencies: claim once per mount, keyed by position
    useLayoutEffect(() => {
      const direction = claimBranchNavigationFocusHandoff(position);
      if (direction === null) {
        return;
      }
      const preferred = direction === "next" ? nextButtonRef.current : previousButtonRef.current;
      const fallback = direction === "next" ? previousButtonRef.current : nextButtonRef.current;
      const target = preferred && !preferred.disabled ? preferred : fallback;
      if (target && !target.disabled) {
        target.focus({ preventScroll: true });
      }
    }, []);

    const selectSibling = (direction: BranchNavigationDirection, node: ChatTreeNode | null) => {
      if (node) {
        requestBranchNavigationFocusHandoff(position, direction);
      }
      onSelectNode(node);
    };
    const hasPendingRemoteUpdate = messageId !== null && pendingRemoteUpdate?.targetMessageId === messageId;

    return (
      <>
        {hasPendingRemoteUpdate ? (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="mb-1 h-6 gap-1 px-2 text-xs"
            data-testid="remote-sibling-update"
            onClick={pendingRemoteUpdate?.onApply}
            aria-label={t("chat.remoteChange.siblingApply")}
            title={t("chat.remoteChange.siblingApply")}
          >
            <GitBranch className="h-3 w-3" />
            {t("chat.remoteChange.siblingApply")}
          </Button>
        ) : null}
        <div
          className="message-header-overlay contextual-header-fine z-10 mb-1 flex min-w-0 items-center rounded-md border border-border bg-background shadow-sm"
          data-prevent-edit
        >
          <div className="contextual-action-fine flex h-8 items-center">
            <span
              role="status"
              data-testid="message-position"
              aria-label={t("chat.messageNavigation.messageNumberLabel", { position })}
              className={`flex h-8 items-center rounded-l-[calc(0.375rem-1px)] px-2 text-xs tabular-nums ${getRoleHeaderStyle(message.role)}`}
            >
              #{formatNumber(position)}
            </span>
            <div className="flex h-8 items-center bg-violet-100 dark:bg-violet-950/40">
              <Button
                ref={previousButtonRef}
                variant="ghost"
                size="icon-sm"
                onClick={() => selectSibling("previous", previousSiblingNode)}
                className="touch-target rounded-none hover:bg-violet-200 dark:hover:bg-violet-900/60"
                disabled={!previousSiblingNode}
                aria-label={t("chat.messageNavigation.previous")}
                title={t("chat.messageNavigation.previous")}
              >
                <ArrowLeft className="h-3 w-3" />
              </Button>
              {siblingPosition ? (
                <span
                  role="status"
                  aria-label={siblingPositionLabel ?? undefined}
                  className="min-w-8 text-center text-xs tabular-nums"
                >
                  {formatNumber(siblingPosition.current)}/{formatNumber(siblingPosition.total)}
                </span>
              ) : null}
              <Button
                ref={nextButtonRef}
                variant="ghost"
                size="icon-sm"
                onClick={() => selectSibling("next", nextSiblingNode)}
                className="touch-target rounded-none hover:bg-violet-200 dark:hover:bg-violet-900/60"
                disabled={!nextSiblingNode}
                aria-label={t("chat.messageNavigation.next")}
                title={t("chat.messageNavigation.next")}
              >
                <ArrowRight className="h-3 w-3" />
              </Button>
              <BranchToggle messageId={messageId} chatTree={chatTree} onSelectMessage={onSelectMessage} />
            </div>
          </div>
          <Suspense fallback={null}>
            <MessageDetails message={message} chatTree={chatTree} />
          </Suspense>
          <MessageActionBar
            context={{ message, chatTree }}
            onEdit={onStartEdit ? () => onStartEdit(message) : undefined}
            {...actionBar}
          />
        </div>
      </>
    );
  },
);
MessageHeader.displayName = "MessageHeader";
