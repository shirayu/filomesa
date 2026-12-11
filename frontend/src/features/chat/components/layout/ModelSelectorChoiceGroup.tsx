import type { ReactNode } from "react";

export interface ModelSelectorChoiceOption<Value extends string = string> {
  value: Value;
  label: ReactNode | ((isSelected: boolean) => ReactNode);
}

interface ModelSelectorChoiceGroupProps<Value extends string> {
  label: string;
  value: Value;
  options: readonly ModelSelectorChoiceOption<Value>[];
  onValueChange: (value: Value) => void;
  variant?: "default" | "capability";
}

export function ModelSelectorChoiceGroup<Value extends string>({
  label,
  value,
  options,
  onValueChange,
  variant = "default",
}: ModelSelectorChoiceGroupProps<Value>) {
  return (
    <div className="flex items-start gap-2">
      <div className="w-20 shrink-0 pt-1 text-xs font-medium text-muted-foreground">{label}</div>
      <div className="flex flex-1 flex-wrap gap-1" role="radiogroup" aria-label={label}>
        {options.map((option) => {
          const isSelected = option.value === value;
          return (
            <label
              key={option.value}
              className={
                variant === "capability"
                  ? `inline-flex min-h-7 max-w-full cursor-pointer items-center rounded-md px-1 py-1 text-xs ${isSelected ? "font-medium" : "text-muted-foreground hover:text-foreground"}`
                  : isSelected
                    ? "inline-flex min-h-7 max-w-full cursor-pointer items-center rounded-md border border-info bg-info px-2.5 py-1 text-xs font-medium text-info-foreground"
                    : "inline-flex min-h-7 max-w-full cursor-pointer items-center rounded-md border border-border bg-background px-2.5 py-1 text-xs text-foreground hover:bg-muted"
              }
            >
              <input
                type="radio"
                className="sr-only"
                checked={isSelected}
                onChange={() => onValueChange(option.value)}
              />
              <span className="truncate">
                {typeof option.label === "function" ? option.label(isSelected) : option.label}
              </span>
            </label>
          );
        })}
      </div>
    </div>
  );
}
