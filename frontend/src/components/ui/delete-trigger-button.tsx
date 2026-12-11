import type { VariantProps } from "class-variance-authority";
import { Trash2 } from "lucide-react";
import type { ComponentProps } from "react";
import type { buttonVariants } from "@/components/ui/button";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { cn } from "@/lib/utils";

type DeleteTriggerButtonProps = ComponentProps<"button"> & {
  size?: VariantProps<typeof buttonVariants>["size"];
  iconClassName?: string;
};

/**
 * For delete controls that only open a confirmation dialog or select a
 * pending target; the confirmation dialog's destructive action carries the
 * destructive affordance instead. Do not use this for controls that delete
 * immediately without a confirmation step.
 */
export const DeleteTriggerButton = ({ className, iconClassName, size, ...props }: DeleteTriggerButtonProps) => (
  // lint: destructive-action-variant-exempt - shared trigger for delete controls that hand off to a confirmation dialog
  <SurfaceIconButton size={size} className={cn("hover:text-destructive", className)} {...props}>
    <Trash2 className={cn("h-4 w-4", iconClassName)} />
  </SurfaceIconButton>
);
