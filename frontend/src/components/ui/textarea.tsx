import * as React from "react";

import { cn, textFieldClassName } from "@/lib/utils";

const Textarea = React.forwardRef<HTMLTextAreaElement, React.ComponentProps<"textarea">>(
  ({ className, ...props }, ref) => {
    // lint: primitive-type-exempt - DOM control identifier
    const generatedId = React.useId();
    // lint: primitive-type-exempt - DOM control identifier
    const textareaId = props.id ?? generatedId;
    const textareaName = props.name ?? textareaId;

    return (
      <textarea
        className={cn("flex min-h-[80px] w-full px-3 py-2", textFieldClassName, className)}
        id={textareaId}
        name={textareaName}
        ref={ref}
        {...props}
      />
    );
  },
);
Textarea.displayName = "Textarea";

export { Textarea };
