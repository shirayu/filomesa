import { GitBranch } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverTrigger } from "@/components/ui/popover";
import { useBranchNavigation } from "@/features/chat/messages/hooks";
import { MessageNavigationPopoverContent } from "@/features/chat/messages/navigation/MessageNavigationPopoverContent";
import { MessageNavigationRow } from "@/features/chat/messages/navigation/MessageNavigationRow";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";
import type { ChatTree } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { formatNumber } from "@/utils/formatNumber";

interface BranchToggleProps {
  messageId: MessageId | null;
  chatTree: ChatTree;
  onSelectMessage: (messageId: MessageId | null) => void;
}

/**
 * Branch selection UI component.
 * Displays a popover with all sibling branches when available.
 */
export const BranchToggle = ({ messageId, chatTree, onSelectMessage }: BranchToggleProps) => {
  const { t } = useTranslation();
  const { hasSiblings, sortedSiblings, currentIndex, formatPreview, selectBranch } = useBranchNavigation({
    messageId,
    chatTree,
    onSelectMessage,
  });

  const getRoleLabel = (role: MessageRole) => {
    if (role === MESSAGE_ROLE.USER) return t("chat.roles.user");
    if (role === MESSAGE_ROLE.ASSISTANT) return t("chat.roles.assistant");
    if (role === MESSAGE_ROLE.SYSTEM) return t("chat.roles.system");
    return role;
  };

  const triggerButton = (
    <Button
      variant="ghost"
      size="icon-sm"
      className="contextual-action-fine rounded-none hover:bg-violet-200 dark:hover:bg-violet-900/60"
      aria-label={t("chat.messageNavigation.branch")}
      title={t("chat.messageNavigation.branch")}
      disabled={!hasSiblings || !messageId || currentIndex === -1}
    >
      <GitBranch className="h-3 w-3" />
    </Button>
  );

  if (!hasSiblings || !messageId || currentIndex === -1) {
    return triggerButton;
  }

  return (
    <Popover>
      <PopoverTrigger asChild>{triggerButton}</PopoverTrigger>
      <MessageNavigationPopoverContent align="end" navigationTitle={t("chat.messageNavigation.selectBranch")}>
        <ul className="space-y-1">
          {sortedSiblings.map((sibling, index) => {
            const siblingId = sibling.message.id ?? null;
            const isSelected = siblingId === messageId;
            const preview = formatPreview(sibling);
            const roleLabel = getRoleLabel(sibling.message.role);
            return (
              <MessageNavigationRow
                key={siblingId ?? preview}
                content={{ role: sibling.message.role, roleLabel, preview }}
                isCurrent={isSelected}
                slots={{
                  leading: (
                    <span className="w-4 shrink-0 text-right text-[11px] text-muted-foreground" aria-hidden="true">
                      {formatNumber(index + 1)}
                    </span>
                  ),
                }}
                ariaLabel={`${roleLabel} - ${preview}`}
                onSelect={() => selectBranch(sibling)}
              />
            );
          })}
        </ul>
      </MessageNavigationPopoverContent>
    </Popover>
  );
};
