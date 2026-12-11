import type { ReactNode } from "react";

interface MessageActionLayoutProps {
  children: ReactNode;
}

/**
 * Consistent wrapper for the action buttons and overflow menu.
 */
export const MessageActionLayout = ({ children }: MessageActionLayoutProps) => (
  <div className="contextual-actions flex items-center" data-message-action-region>
    {children}
  </div>
);
