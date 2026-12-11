import type { ComponentProps, ReactNode } from "react";
import { PopoverContent } from "@/components/ui/popover";

// lint: props-count-exempt - Shared popover shell must forward the full PopoverContent surface (positioning, focus, pointer handlers) to its two callers.
export interface MessageNavigationPopoverContentProps extends Omit<ComponentProps<typeof PopoverContent>, "title"> {
  navigationTitle: ReactNode;
  children: ReactNode;
}

/**
 * Shared popover shell for the Branch Navigator and Minimap: same width, padding, and title
 * treatment so the two surfaces read as one system. Body content (row list) stays caller-owned.
 */
export const MessageNavigationPopoverContent = ({
  navigationTitle,
  children,
  className,
  ...popoverContentProps
}: MessageNavigationPopoverContentProps) => {
  return (
    <PopoverContent className={className ?? "w-[min(24rem,calc(100vw-2rem))] p-2"} {...popoverContentProps}>
      <div className="px-2 pb-2 text-xs font-semibold text-muted-foreground">{navigationTitle}</div>
      {children}
    </PopoverContent>
  );
};
