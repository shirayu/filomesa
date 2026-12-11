import type { CSSProperties, ReactNode, Ref } from "react";
import { Button } from "@/components/ui/button";
import { getChatRoleStyle } from "@/features/chat/shared/roles";
import { cn } from "@/lib/utils";
import type { MessageRole } from "@/types/api/contracts.gen";

export type MessageNavigationVisibleRangeIndicator = {
  testSelector: string;
  style?: CSSProperties;
  coverage?: number;
};

export type MessageNavigationRowContent = {
  role: MessageRole;
  roleLabel: string;
  preview: string;
};

export type MessageNavigationRowSlots = {
  leading?: ReactNode;
  trailing?: ReactNode;
};

export interface MessageNavigationRowProps {
  content: MessageNavigationRowContent;
  /** Highlights the row as the current selection/active message, matching the popover's active-state affordance. */
  isCurrent: boolean;
  visibleRangeIndicator?: MessageNavigationVisibleRangeIndicator | null;
  slots?: MessageNavigationRowSlots;
  ariaLabel: string;
  buttonRef?: Ref<HTMLButtonElement>;
  onSelect: () => void;
}

/**
 * Shared row affordance for the Branch Navigator and Minimap popovers: role icon, preview text,
 * current-selection highlight (border-primary + bg-primary/10), and an optional visible-range bar.
 * Keeps both surfaces visually identical; only the visible-range bar's geometry differs by caller.
 */
export const MessageNavigationRow = ({
  content: { role, roleLabel, preview },
  isCurrent,
  visibleRangeIndicator,
  slots: { leading: leadingSlot, trailing: trailingSlot } = {},
  ariaLabel,
  buttonRef,
  onSelect,
}: MessageNavigationRowProps) => {
  const roleStyle = getChatRoleStyle(role);
  const RoleIcon = roleStyle.iconComponent;

  return (
    <li className="relative">
      {visibleRangeIndicator && (
        <span
          aria-hidden="true"
          data-testid={visibleRangeIndicator.testSelector}
          data-visible-range-coverage={visibleRangeIndicator.coverage}
          className="absolute left-0 w-1 bg-orange-500 dark:bg-orange-400"
          style={visibleRangeIndicator.style ?? { top: 0, bottom: 0 }}
        />
      )}
      <Button
        ref={buttonRef}
        type="button"
        variant="ghost"
        size="sm"
        aria-current={isCurrent ? "true" : undefined}
        data-active-message-row={isCurrent ? "true" : undefined}
        className={cn(
          "h-auto w-full justify-start gap-2 whitespace-normal py-1.5 text-left",
          isCurrent ? "border-2 border-primary bg-primary/10" : "border-2 border-transparent",
          visibleRangeIndicator && "pl-3",
          roleStyle.message,
          roleStyle.navigationHover,
        )}
        aria-label={ariaLabel}
        onClick={onSelect}
      >
        {leadingSlot}
        <span className={cn("shrink-0", roleStyle.icon)} aria-hidden="true" title={roleLabel}>
          <RoleIcon className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1 truncate text-xs">{preview}</span>
        {trailingSlot}
      </Button>
    </li>
  );
};
