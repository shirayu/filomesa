export interface NavigationInteraction {
  preventDefault: () => void;
}

export interface NavigationItem {
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  iconClassName?: string;
  href?: string;
  onClick?: (interaction: NavigationInteraction) => void;
  trailingAction?: React.ReactNode;
}
