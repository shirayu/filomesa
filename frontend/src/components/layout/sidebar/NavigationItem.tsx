import type { KeyboardEvent, MouseEvent } from "react";
import { ROUTES } from "@/constants/routes.gen";
import type { NavigationItem } from "@/types/navigation";
import { ButtonItem, LinkItem } from "./NavigationItemParts";

interface NavigationItemRendererProps {
  item: NavigationItem;
  isActive: (path: string) => boolean;
  collapsed?: boolean;
  onNavigate?: () => void;
}

export const NavigationItemRenderer = ({
  item,
  isActive,
  collapsed = false,
  onNavigate,
}: NavigationItemRendererProps) => {
  const Icon = item.icon;
  const active = item.href ? isActive(item.href) : false;
  const isNewChat = item.href === ROUTES.CHAT;

  const handleButtonClick = (e: MouseEvent<HTMLButtonElement>) => {
    if (item.onClick) {
      item.onClick(e);
      onNavigate?.();
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (item.onClick) {
        item.onClick(e);
        onNavigate?.();
      }
    }
  };

  const isButtonItem = item.href === "#" || !item.href;
  const isActionItem = Boolean(item.onClick) && !item.href;

  return (
    <li>
      <div className="relative">
        {isButtonItem ? (
          <ButtonItem
            Icon={Icon}
            iconClassName={item.iconClassName}
            label={item.label}
            collapsed={collapsed}
            onClick={handleButtonClick}
            onKeyDown={handleKeyDown}
            isActionItem={isActionItem}
          />
        ) : (
          <LinkItem
            item={{
              href: item.href,
              Icon,
              iconClassName: item.iconClassName,
              label: item.label,
              active,
              isNewChat,
              trailingAction: item.trailingAction,
            }}
            layout={{ collapsed }}
            actions={{
              onClick: item.onClick,
              onNavigate,
            }}
          />
        )}
      </div>
    </li>
  );
};
