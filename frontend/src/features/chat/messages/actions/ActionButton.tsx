import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface ActionButtonProps {
  onClick: () => void;
  disabled: boolean;
  ariaLabel: string;
  title: string;
  icon: React.ReactNode;
  alwaysVisibleOnCoarse?: boolean;
}

export const ActionButton = ({
  onClick,
  disabled,
  ariaLabel,
  title,
  icon,
  alwaysVisibleOnCoarse,
}: ActionButtonProps) => (
  <Button
    variant="ghost"
    size="icon-sm"
    onClick={onClick}
    className={cn("contextual-action touch-target rounded-none", alwaysVisibleOnCoarse && "contextual-action-coarse")}
    disabled={disabled}
    aria-label={ariaLabel}
    title={title}
  >
    {icon}
  </Button>
);
