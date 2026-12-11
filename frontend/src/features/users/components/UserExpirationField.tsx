import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useDateTime } from "@/lib/datetime";

interface UserExpirationFieldProps {
  value: string | null | undefined;
  onChange: (value: string | null) => void;
  clearable?: boolean;
  disabled?: boolean;
}

export const UserExpirationField = ({
  value,
  onChange,
  clearable = false,
  disabled = false,
}: UserExpirationFieldProps) => {
  const { t } = useTranslation();
  const { toInputValue, fromInputValue } = useDateTime();
  // lint: primitive-type-exempt - DOM control identifier
  const inputId = useId();

  return (
    <div className="space-y-2">
      <Label htmlFor={inputId}>{t("users.expiration.label")}</Label>
      <div className="flex items-center gap-2">
        <Input
          id={inputId}
          type="datetime-local"
          value={value ? toInputValue(value) : ""}
          onChange={(event) => onChange(event.target.value ? fromInputValue(event.target.value) : null)}
          disabled={disabled}
          data-testid="user-expiration-input"
        />
        {clearable ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onChange(null)}
            disabled={!value || disabled}
            data-testid="user-expiration-clear-button"
          >
            {t("users.expiration.clear")}
          </Button>
        ) : null}
      </div>
    </div>
  );
};
