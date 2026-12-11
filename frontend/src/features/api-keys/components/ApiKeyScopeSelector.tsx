import { useTranslation } from "react-i18next";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { USER_ROLE_VALUES, type UserRole } from "@/types/api/contracts.gen";

interface ApiKeyScopeSelectorProps {
  selectedScope: UserRole | null;
  onScopeChange: (scope: UserRole) => void;
  scopes?: readonly UserRole[];
  disabled?: boolean;
  showValidationError?: boolean;
}

export const ApiKeyScopeSelector = ({
  selectedScope,
  onScopeChange,
  scopes = USER_ROLE_VALUES,
  disabled = false,
  showValidationError = false,
}: ApiKeyScopeSelectorProps) => {
  const { t } = useTranslation();
  const handleScopeChange = (value: string) => {
    const scope = scopes.find((candidate) => candidate === value);
    if (scope) {
      onScopeChange(scope);
    }
  };

  return (
    <div className={SURFACE_LAYOUT.settingsField.formValue}>
      <Label>
        {t("apiKeys.create.form.scope")}
        <span className="text-red-500 ml-1">*</span>
      </Label>
      <RadioGroup
        value={selectedScope}
        onValueChange={handleScopeChange}
        disabled={disabled}
        data-testid="api-key-scope-selector"
      >
        {scopes.map((scope) => {
          // lint: closed-contract-boundary-exempt - RadioGroupItem value prop is a plain HTML input string-typed API
          const optionValue: string = scope;
          return (
            <div key={scope} className="flex items-center space-x-2">
              <RadioGroupItem value={optionValue} id={`scope-${scope}`} />
              <Label htmlFor={`scope-${scope}`} className="text-sm font-normal">
                {t(`apiKeys.create.form.scopeOptions.${scope}`)}
              </Label>
            </div>
          );
        })}
      </RadioGroup>
      {showValidationError && (
        <div className={SURFACE_LAYOUT.settingsField.error} role="alert">
          {t("apiKeys.create.form.scopeRequired")}
        </div>
      )}
    </div>
  );
};
