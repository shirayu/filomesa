import * as PopoverPrimitive from "@radix-ui/react-popover";
import { X } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

const Popover = PopoverPrimitive.Root;

const PopoverTrigger = PopoverPrimitive.Trigger;

const PopoverContent = React.forwardRef<
  React.ElementRef<typeof PopoverPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof PopoverPrimitive.Content>
>(({ className, align = "center", sideOffset = 4, collisionPadding = 16, ...props }, ref) => (
  <PopoverPrimitive.Portal>
    <PopoverPrimitive.Content
      ref={ref}
      align={align}
      sideOffset={sideOffset}
      collisionPadding={collisionPadding}
      className={cn(
        "z-50 w-72 rounded-md border border-border/60 bg-popover p-4 text-popover-foreground shadow-lg outline-none data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 origin-[--radix-popover-content-transform-origin]",
        className,
      )}
      {...props}
    />
  </PopoverPrimitive.Portal>
));
PopoverContent.displayName = PopoverPrimitive.Content.displayName;

/**
 * Styled to match DialogContent's built-in close button (touch target, hover
 * background, focus ring) so close affordances look and behave the same
 * across popovers and dialogs.
 */
const PopoverCloseButton = React.forwardRef<
  React.ElementRef<typeof PopoverPrimitive.Close>,
  Omit<React.ComponentPropsWithoutRef<typeof PopoverPrimitive.Close>, "children"> & { closeLabel: string }
>(({ className, closeLabel, ...props }, ref) => (
  <PopoverPrimitive.Close
    ref={ref}
    className={cn(
      "touch-target absolute right-2 top-2 inline-flex size-8 items-center justify-center rounded-sm opacity-70 ring-offset-background transition-opacity hover:bg-accent hover:text-accent-foreground hover:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none",
      className,
    )}
    aria-label={closeLabel}
    {...props}
  >
    <X className="h-4 w-4" />
  </PopoverPrimitive.Close>
));
PopoverCloseButton.displayName = "PopoverCloseButton";

export { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger };
