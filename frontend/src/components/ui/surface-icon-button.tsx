import type { VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";
import { Button, type buttonVariants } from "@/components/ui/button";

type SurfaceIconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  asChild?: boolean;
  size?: VariantProps<typeof buttonVariants>["size"];
  hitArea?: VariantProps<typeof buttonVariants>["hitArea"];
};

/**
 * Icon-only supporting action on an existing surface such as a table row or
 * card. The surface owns the boundary, so these actions remain borderless.
 */
export const SurfaceIconButton = (props: SurfaceIconButtonProps) => <Button variant="ghost" {...props} />;
