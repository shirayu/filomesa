import { ChevronRight, Pin } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

export type ParametersSidebarActionsProps = {
  isPinned: boolean;
  onPinToggle?: () => void;
  onCollapse?: () => void;
};

export const ParametersSidebarActions = ({ isPinned, onPinToggle, onCollapse }: ParametersSidebarActionsProps) => {
  const { t } = useTranslation();
  if (!onPinToggle && !onCollapse) return null;

  const pinLabel = t("chat.actions.pinToolsPanel");
  const unpinLabel = t("chat.actions.unpinToolsPanel");
  const collapseLabel = t("chat.actions.collapseToolsPanel");

  return (
    <div className="flex items-center gap-1">
      {onPinToggle && (
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={onPinToggle}
          aria-label={isPinned ? unpinLabel : pinLabel}
          aria-pressed={isPinned}
          data-testid={isPinned ? "chat-parameters-unpin" : "chat-parameters-pin"}
          title={isPinned ? unpinLabel : pinLabel}
        >
          <Pin
            className="h-4 w-4"
            data-testid={isPinned ? "chat-parameters-pinned-icon" : "chat-parameters-unpinned-icon"}
            fill={isPinned ? "currentColor" : "none"}
          />
        </Button>
      )}
      {onCollapse && (
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={onCollapse}
          aria-label={collapseLabel}
          data-testid="chat-parameters-collapse"
          title={collapseLabel}
        >
          <ChevronRight className="h-4 w-4" />
        </Button>
      )}
    </div>
  );
};
