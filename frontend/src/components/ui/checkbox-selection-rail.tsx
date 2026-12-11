import type { CheckedState } from "@radix-ui/react-checkbox";
import { Checkbox } from "@/components/ui/checkbox";
import { cn } from "@/lib/utils";

type CheckboxSelectionRailProps = {
  id: string;
  className?: string;
  checked?: CheckedState;
  disabled?: boolean;
  onCheckedChange?: (checked: CheckedState) => void;
  "aria-label": string;
};

/** A full-height selection rail for selectable rows or cards. */
export const CheckboxSelectionRail = ({ className, disabled, ...props }: CheckboxSelectionRailProps) => (
  <label
    htmlFor={props.id}
    className={cn(
      "self-stretch flex w-14 shrink-0 items-center justify-center border-r border-border/60 bg-muted/20 transition-colors hover:bg-accent/40",
      disabled ? "cursor-not-allowed" : "cursor-pointer",
      className,
    )}
  >
    <Checkbox {...props} disabled={disabled} />
  </label>
);
