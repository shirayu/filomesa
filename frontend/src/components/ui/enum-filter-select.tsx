import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

export interface EnumFilterOption<Value extends string = string> {
  value: Value;
  label: string;
}

interface EnumFilterSelectProps<Value extends string> {
  label?: string;
  ariaLabel: string;
  value: Value;
  onValueChange: (value: Value) => void;
  options: readonly EnumFilterOption<Value>[];
  placeholder?: string;
  className?: string;
}

export function EnumFilterSelect<Value extends string>({
  label,
  ariaLabel,
  value,
  onValueChange,
  options,
  placeholder,
  className,
}: EnumFilterSelectProps<Value>) {
  const handleValueChange = (nextValue: string) => {
    const option = options.find(({ value: optionValue }) => optionValue === nextValue);
    if (option) {
      onValueChange(option.value);
    }
  };

  return (
    <>
      {label && <span className="text-sm font-medium">{label}</span>}
      <Select value={value} onValueChange={handleValueChange}>
        <SelectTrigger className={cn("w-[180px]", className)} aria-label={ariaLabel}>
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </>
  );
}
