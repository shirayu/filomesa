import { X } from "lucide-react";
import * as React from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

type ClearableSearchInputProps = Omit<React.ComponentProps<"input">, "onChange" | "value"> & {
  value: string;
  onValueChange: (value: string) => void;
};

const ClearableSearchInput = React.forwardRef<HTMLInputElement, ClearableSearchInputProps>(
  ({ className, onValueChange, value, ...props }, ref) => {
    const { t } = useTranslation();
    const inputRef = React.useRef<HTMLInputElement>(null);
    const setInputRef = (element: HTMLInputElement | null) => {
      inputRef.current = element;
      if (typeof ref === "function") ref(element);
      else if (ref) ref.current = element;
    };

    return (
      <div className="relative w-full">
        <Input
          {...props}
          ref={setInputRef}
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          className={cn("pr-10", className)}
        />
        {value.length > 0 && (
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="absolute top-1/2 right-1 -translate-y-1/2"
            aria-label={t("common.actions.clearSearch")}
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => {
              onValueChange("");
              inputRef.current?.focus();
            }}
          >
            <X aria-hidden="true" />
          </Button>
        )}
      </div>
    );
  },
);

ClearableSearchInput.displayName = "ClearableSearchInput";

export { ClearableSearchInput };
