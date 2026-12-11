import * as React from "react";

import { cn, textFieldClassName } from "@/lib/utils";

const Input = React.forwardRef<HTMLInputElement, React.ComponentProps<"input">>(
  ({ className, type, ...props }, ref) => {
    return (
      <input
        type={type}
        className={cn(
          "touch-target flex h-10 w-full px-3 py-2 file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground",
          textFieldClassName,
          className,
        )}
        ref={ref}
        {...props}
      />
    );
  },
);
Input.displayName = "Input";

export { Input };
