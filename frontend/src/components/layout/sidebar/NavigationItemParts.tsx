import type { ComponentType, KeyboardEvent, MouseEvent, ReactNode } from "react";
import { Link } from "react-router";
import { cn } from "@/lib/utils";
import type { NavigationInteraction } from "@/types/navigation";
import { getSidebarLinkState } from "./sidebarLinkState";

interface CollapsedContentProps {
  label: string;
}

const CollapsedContent = ({ label }: CollapsedContentProps) => <span className="ml-3 truncate">{label}</span>;

interface ButtonItemProps {
  Icon: ComponentType<{ className?: string }>;
  iconClassName?: string;
  label: string;
  collapsed: boolean;
  onClick: (e: MouseEvent<HTMLButtonElement>) => void;
  onKeyDown: (e: KeyboardEvent<HTMLButtonElement>) => void;
  isActionItem: boolean;
}

export const ButtonItem = ({
  Icon,
  iconClassName,
  label,
  collapsed,
  onClick,
  onKeyDown,
  isActionItem,
}: ButtonItemProps) => (
  <button
    type="button"
    onClick={onClick}
    onKeyDown={onKeyDown}
    className={cn(
      "flex items-center rounded-lg text-sm font-medium transition-colors text-left",
      collapsed ? "size-8 justify-center mx-auto" : "w-full px-3 py-2",
      isActionItem ? "cursor-pointer hover:bg-accent hover:text-accent-foreground" : "cursor-default opacity-50",
      "text-muted-foreground",
    )}
    title={collapsed ? label : undefined}
    disabled={!isActionItem}
  >
    <Icon className={cn("h-4 w-4 flex-shrink-0", iconClassName)} />
    {!collapsed && <CollapsedContent label={label} />}
  </button>
);

type LinkItemModel = {
  href?: string;
  Icon: ComponentType<{ className?: string }>;
  iconClassName?: string;
  label: string;
  active: boolean;
  isNewChat: boolean;
  trailingAction?: ReactNode;
};

type LinkItemLayout = {
  collapsed: boolean;
};

type LinkItemActions = {
  onClick?: (interaction: NavigationInteraction) => void;
  onNavigate?: () => void;
};

type LinkItemProps = {
  item: LinkItemModel;
  layout: LinkItemLayout;
  actions: LinkItemActions;
};

const getLinkItemTextColorClass = (active: boolean, isNewChat: boolean) => {
  if (active) {
    return undefined;
  }

  if (isNewChat) {
    return "text-accent-foreground";
  }

  return "text-muted-foreground";
};

const LinkItemContent = ({
  Icon,
  iconClassName,
  label,
  collapsed,
}: Pick<LinkItemModel, "Icon" | "iconClassName" | "label"> & LinkItemLayout) => (
  <>
    <Icon className={cn("h-4 w-4 flex-shrink-0", iconClassName)} />
    {!collapsed && <span className="ml-3 truncate">{label}</span>}
  </>
);

export const LinkItem = ({ item, layout, actions }: LinkItemProps) => {
  const { href, Icon, iconClassName, label, active, isNewChat, trailingAction } = item;
  const { collapsed } = layout;
  const { onClick, onNavigate } = actions;
  const activeState = getSidebarLinkState(active);
  const textColorClass = getLinkItemTextColorClass(active, isNewChat);
  const contentIconClassName = active ? undefined : iconClassName;

  const commonClassName = cn(
    "flex items-center rounded-lg text-sm font-medium transition-colors cursor-pointer",
    collapsed ? "size-8 justify-center" : "px-3 py-2 flex-1",
    "hover:bg-accent hover:text-accent-foreground",
    activeState.activeClassName,
    textColorClass,
  );

  const handleClick = (e: MouseEvent) => {
    onClick?.(e);
    onNavigate?.();
  };

  if (!href && !onClick) {
    return null;
  }

  const mainAction = href ? (
    <Link
      to={href}
      className={commonClassName}
      title={collapsed ? label : undefined}
      aria-current={activeState.ariaCurrent}
      onClick={handleClick}
    >
      <LinkItemContent Icon={Icon} iconClassName={contentIconClassName} label={label} collapsed={collapsed} />
    </Link>
  ) : (
    <button type="button" onClick={handleClick} className={commonClassName} title={collapsed ? label : undefined}>
      <LinkItemContent Icon={Icon} iconClassName={contentIconClassName} label={label} collapsed={collapsed} />
    </button>
  );

  return (
    <div className={cn("flex items-center gap-1", collapsed && "justify-center")}>
      {mainAction}
      {!collapsed && trailingAction ? <div className="shrink-0">{trailingAction}</div> : null}
    </div>
  );
};
