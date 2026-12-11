import { ChevronLeft, PanelLeftOpen, Pin } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/constants/routes.gen";

interface SidebarHeaderProps {
  isPinned: boolean;
  isPeekOpen?: boolean;
  onPinToggle?: () => void;
  onCollapse?: () => void;
  onPeekEnter?: () => void;
  notificationBell?: ReactNode;
}

export const SidebarHeader = ({
  isPinned,
  isPeekOpen = false,
  onPinToggle,
  onCollapse,
  onPeekEnter,
  notificationBell,
}: SidebarHeaderProps) => {
  const { t } = useTranslation();
  const isExpanded = isPinned || isPeekOpen;
  const pinLabel = t("navigation.pinSidebar");
  const unpinLabel = t("navigation.unpinSidebar");
  const collapseLabel = t("navigation.collapseSidebar");

  return (
    <div className="p-4 border-b border-border flex items-center justify-between flex-shrink-0">
      {isExpanded ? (
        <>
          <Link to={ROUTES.ROOT}>
            <h2 className="text-lg font-semibold text-foreground hover:opacity-80 transition-opacity cursor-pointer">
              {t("navigation.application")}
            </h2>
          </Link>
          <div className="flex items-center gap-1">
            {notificationBell}
            {onPinToggle && (
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={onPinToggle}
                aria-label={isPinned ? unpinLabel : pinLabel}
                aria-pressed={isPinned}
                data-testid={isPinned ? "sidebar-unpin" : "sidebar-pin"}
                title={isPinned ? unpinLabel : pinLabel}
              >
                <Pin
                  className="h-4 w-4"
                  data-testid={isPinned ? "sidebar-pinned-icon" : "sidebar-unpinned-icon"}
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
                data-testid="sidebar-collapse"
                title={collapseLabel}
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>
            )}
          </div>
        </>
      ) : (
        <div className="flex flex-col items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={onPinToggle}
            onFocus={onPeekEnter}
            onPointerEnter={onPeekEnter}
            data-testid="sidebar-rail-trigger"
            title={pinLabel}
            aria-label={pinLabel}
          >
            <PanelLeftOpen className="h-4 w-4" />
          </Button>
          {notificationBell}
        </div>
      )}
    </div>
  );
};
