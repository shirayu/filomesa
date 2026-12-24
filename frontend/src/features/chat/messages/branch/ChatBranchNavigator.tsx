import { Check, GitBranch } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverTrigger } from "@/components/ui/popover";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import type { VisibleMessageRange } from "@/features/chat/messages/display/MessageList/useVisibleMessageRange";
import { MessageNavigationPopoverContent } from "@/features/chat/messages/navigation/MessageNavigationPopoverContent";
import { MessageNavigationRow } from "@/features/chat/messages/navigation/MessageNavigationRow";
import { findLatestLeafNodeInSubtree, getSiblingNodes, resolveActiveBranchNodes } from "@/features/chat/messages/tree";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { cn } from "@/lib/utils";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { useBranchNavigatorVisibleRangeSnapshot } from "./useBranchNavigatorVisibleRangeSnapshot";

export interface ChatBranchNavigatorProps {
  tree: ChatTree;
  activeMessageId: MessageId | null;
  onSelectNode: (targetMessageId: MessageId | null) => void;
  hasContent: boolean;
  visibleMessageRange?: VisibleMessageRange | null;
  /** Notifies the caller of the popover's open state so it can gate visible-range tracking upstream. */
  onOpenChange?: (open: boolean) => void;
}

interface NavigatorLevel {
  key: string;
  selected: ChatTreeNode;
  siblings: ChatTreeNode[];
}

const PREVIEW_LIMIT = 32;

const getRoleLabel = (role: Message["role"], t: (key: string) => string) => {
  if (role === MESSAGE_ROLE.USER) return t("chat.roles.user");
  if (role === MESSAGE_ROLE.ASSISTANT) return t("chat.roles.assistant");
  if (role === MESSAGE_ROLE.SYSTEM) return t("chat.roles.system");
  return role;
};

const formatPreview = (node: ChatTreeNode, t: (key: string) => string) => {
  const content = extractDisplayText(node.message).trim();
  if (!content) {
    return t("chat.branchNavigator.emptyContent");
  }
  if (content.length <= PREVIEW_LIMIT) {
    return content;
  }
  return `${content.slice(0, PREVIEW_LIMIT)}…`;
};

interface BranchSiblingRowProps {
  sibling: ChatTreeNode;
  position: number;
  isSelected: boolean;
  isVisible: boolean;
  onSelect: (node: ChatTreeNode) => void;
}

const BranchSiblingRow = ({ sibling, position, isSelected, isVisible, onSelect }: BranchSiblingRowProps) => {
  const { t } = useTranslation();
  const roleLabel = getRoleLabel(sibling.message.role, t);
  const preview = formatPreview(sibling, t);

  return (
    <MessageNavigationRow
      content={{ role: sibling.message.role, roleLabel, preview }}
      isCurrent={isSelected}
      visibleRangeIndicator={
        isVisible
          ? { testSelector: "chat-branch-navigator-visible-range-indicator", style: { top: 0, bottom: 0 } }
          : null
      }
      slots={{
        leading: (
          <span className="w-4 shrink-0 text-right text-[11px] text-muted-foreground" aria-hidden="true">
            {position}
          </span>
        ),
        trailing: (
          <span className="flex w-4 shrink-0 justify-end">
            {isSelected && <Check className="h-3.5 w-3.5 text-primary" aria-hidden="true" />}
          </span>
        ),
      }}
      ariaLabel={`${roleLabel}${isSelected ? ` (${t("chat.branchNavigator.currentSelection")})` : ""} - ${preview}`}
      onSelect={() => onSelect(sibling)}
    />
  );
};

/**
 * On-demand branch picker, opened from the header's GitBranch trigger button.
 * Wraps the trigger itself (Minimap's pattern) so the caller only needs to render
 * this component in place of the plain button.
 */
export const ChatBranchNavigator = ({
  tree,
  activeMessageId,
  onSelectNode,
  hasContent,
  visibleMessageRange = null,
  onOpenChange,
}: ChatBranchNavigatorProps) => {
  const { t } = useTranslation();
  const isDesktop = useMediaQuery(MEDIA_QUERIES.md);
  const [open, setOpenState] = useState(false);

  const setOpen = useCallback(
    (next: boolean) => {
      setOpenState(next);
      onOpenChange?.(next);
    },
    [onOpenChange],
  );

  useEffect(() => {
    if (open && !hasContent) {
      // biome-ignore lint/nursery/useReactCompiler: closing must notify the owner through onOpenChange, which cannot run during render
      setOpen(false);
    }
  }, [open, hasContent, setOpen]);

  const branchNodes = useMemo(() => resolveActiveBranchNodes(tree, activeMessageId), [tree, activeMessageId]);

  const levels = useMemo<NavigatorLevel[]>(() => {
    if (branchNodes.length === 0) {
      return [];
    }

    return branchNodes
      .map((node, index) => {
        const siblings = getSiblingNodes(tree, node.message.id ?? null);
        return {
          key: node.message.id ?? `level-${index}`,
          selected: node,
          siblings,
        };
      })
      .filter((level) => level.siblings.length > 1);
  }, [tree, branchNodes]);

  const visibleMessageIds = useBranchNavigatorVisibleRangeSnapshot(open, visibleMessageRange, branchNodes);

  const handleSelect = (node: ChatTreeNode) => {
    const targetId = findLatestLeafNodeInSubtree(node).message.id ?? node.message.id ?? null;
    onSelectNode(targetId);
    setOpen(false);
  };

  const branchNavigatorToggleLabel = open ? t("chat.branchNavigator.hide") : t("chat.branchNavigator.show");

  if (!isDesktop) return null;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          type="button"
          disabled={!hasContent}
          aria-pressed={open}
          aria-label={branchNavigatorToggleLabel}
          aria-haspopup="dialog"
          title={branchNavigatorToggleLabel}
          className={
            open
              ? "bg-accent text-accent-foreground hover:bg-accent hover:text-accent-foreground focus-visible:bg-accent"
              : undefined
          }
        >
          <GitBranch className="h-4 w-4" />
        </Button>
      </PopoverTrigger>
      <MessageNavigationPopoverContent
        align="start"
        aria-label={t("chat.messageNavigation.branch")}
        data-testid="chat-branch-navigator-popover"
        navigationTitle={t("chat.messageNavigation.branch")}
      >
        <div className="max-h-[min(70vh,32rem)] space-y-3 overflow-y-auto pr-1">
          {levels.map(
            (level, levelIndex): ReactNode => (
              <div key={level.key} className={cn(levelIndex > 0 && "border-t border-border pt-2")}>
                <p className="mb-1 px-1 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                  {t("chat.branchNavigator.levelLabel", {
                    level: levelIndex + 1,
                    count: level.siblings.length,
                  })}
                </p>
                <ul className="space-y-1">
                  {level.siblings.map((sibling, siblingIndex) => {
                    const siblingId = sibling.message.id ?? null;
                    const siblingKey = siblingId ?? level.key;
                    const isSelected = sibling.message.id === level.selected.message.id;
                    const isVisible = siblingId !== null && (visibleMessageIds?.has(siblingId) ?? false);

                    return (
                      <BranchSiblingRow
                        key={siblingKey}
                        sibling={sibling}
                        position={siblingIndex + 1}
                        isSelected={isSelected}
                        isVisible={isVisible}
                        onSelect={handleSelect}
                      />
                    );
                  })}
                </ul>
              </div>
            ),
          )}
        </div>
      </MessageNavigationPopoverContent>
    </Popover>
  );
};
