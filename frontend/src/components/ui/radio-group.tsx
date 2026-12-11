import * as React from "react";

import { cn } from "@/lib/utils";

interface RadioGroupContextValue {
  name: string;
  value?: string | null;
  onValueChange?: (value: string) => void;
  disabled?: boolean;
}

const RadioGroupContext = React.createContext<RadioGroupContextValue | null>(null);

interface RadioGroupProps extends Omit<React.ComponentPropsWithoutRef<"div">, "onChange"> {
  value?: string | null;
  onValueChange?: (value: string) => void;
  disabled?: boolean;
  name?: string;
}

const RadioGroup = React.forwardRef<HTMLDivElement, RadioGroupProps>(
  ({ className, value, onValueChange, disabled, name, ...props }, ref) => {
    const generatedName = React.useId();

    return (
      <RadioGroupContext.Provider value={{ name: name ?? generatedName, value, onValueChange, disabled }}>
        <div ref={ref} role="radiogroup" className={cn("grid gap-2", className)} {...props} />
      </RadioGroupContext.Provider>
    );
  },
);
RadioGroup.displayName = "RadioGroup";

interface RadioGroupItemProps extends Omit<React.ComponentPropsWithoutRef<"input">, "type" | "value" | "onChange"> {
  value: string;
}

const RadioGroupItem = React.forwardRef<HTMLInputElement, RadioGroupItemProps>(
  ({ className, value, disabled, ...props }, ref) => {
    const context = React.useContext(RadioGroupContext);

    return (
      <input
        ref={ref}
        type="radio"
        name={context?.name}
        value={value}
        checked={context?.value === value}
        disabled={disabled ?? context?.disabled}
        onChange={() => context?.onValueChange?.(value)}
        className={cn(
          "h-4 w-4 shrink-0 accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
          className,
        )}
        {...props}
      />
    );
  },
);
RadioGroupItem.displayName = "RadioGroupItem";

export { RadioGroup, RadioGroupItem };
