import { Loader2 } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils";

type SwitchData = {
  value?: string;
};

type SwitchState = {
  disabled?: boolean;
};

type SwitchActions = {
  onCheckedChange?: (checked: boolean) => void;
};

type SwitchOptions = {
  checked?: boolean;
  defaultChecked?: boolean;
  loading?: boolean;
  locked?: boolean;
  name?: string;
  required?: boolean;
  size?: "default" | "sm";
};

// lint: props-count-exempt - UI switch primitive mirrors button semantics plus controlled and form state.
type SwitchProps = Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "defaultValue" | "onChange" | "value"> &
  SwitchData &
  SwitchState &
  SwitchActions &
  SwitchOptions;

const Switch = React.forwardRef<HTMLButtonElement, SwitchProps>(
  (
    {
      className,
      checked,
      defaultChecked = false,
      disabled = false,
      loading = false,
      locked = false,
      name,
      required,
      size = "default",
      value = "on",
      onCheckedChange,
      onClick,
      ...props
    },
    ref,
  ) => {
    const isControlled = checked !== undefined;
    const [uncontrolledChecked, setUncontrolledChecked] = React.useState(defaultChecked);
    const isChecked = isControlled ? checked : uncontrolledChecked;

    const handleClick = React.useCallback(
      (event: React.MouseEvent<HTMLButtonElement>) => {
        onClick?.(event);
        if (event.defaultPrevented || disabled) {
          return;
        }

        const nextChecked = !isChecked;
        if (!isControlled) {
          setUncontrolledChecked(nextChecked);
        }
        onCheckedChange?.(nextChecked);
      },
      [disabled, isChecked, isControlled, onCheckedChange, onClick],
    );

    return (
      <>
        <button
          {...props}
          ref={ref}
          type="button"
          role="switch"
          aria-checked={isChecked}
          aria-required={required}
          data-state={isChecked ? "checked" : "unchecked"}
          data-disabled={disabled ? "" : undefined}
          disabled={disabled}
          onClick={handleClick}
          className={cn(
            "peer inline-flex shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:opacity-50",
            size === "sm" ? "h-5 w-9" : "h-6 w-11",
            locked && isChecked ? "bg-orange-500" : "data-[state=checked]:bg-green-500 data-[state=unchecked]:bg-input",
            className,
          )}
        >
          <span
            className={cn(
              "pointer-events-none block rounded-full bg-background shadow-lg ring-0 transition-transform data-[state=unchecked]:translate-x-0",
              size === "sm"
                ? "h-4 w-4 data-[state=checked]:translate-x-4"
                : "h-5 w-5 data-[state=checked]:translate-x-5",
              "flex items-center justify-center",
            )}
            data-state={isChecked ? "checked" : "unchecked"}
          >
            {loading && <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />}
          </span>
        </button>
        {name ? (
          <input
            type="checkbox"
            aria-hidden="true"
            tabIndex={-1}
            className="hidden"
            name={name}
            value={value}
            checked={isChecked}
            readOnly
            required={required}
            disabled={disabled}
          />
        ) : null}
      </>
    );
  },
);

Switch.displayName = "Switch";

export { Switch };
