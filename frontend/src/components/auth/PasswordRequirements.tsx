import { CheckCircle2, Circle, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { PASSWORD_REQUIREMENTS_CONTRACT } from "@/types/api/contracts.gen";
import { getPasswordRequirementState, PASSWORD_REQUIREMENTS } from "@/utils/passwordRequirements";

interface PasswordRequirementsProps {
  password: string;
}

export function PasswordRequirements({ password }: PasswordRequirementsProps) {
  const { t } = useTranslation();
  const state = getPasswordRequirementState(password);
  const labels = {
    length: t("auth.passwordRequirements.length", {
      min: PASSWORD_REQUIREMENTS_CONTRACT.minLength,
      max: PASSWORD_REQUIREMENTS_CONTRACT.maxLength,
    }),
    uppercase: t("auth.passwordRequirements.uppercase"),
    lowercase: t("auth.passwordRequirements.lowercase"),
    digit: t("auth.passwordRequirements.digit"),
    special: t("auth.passwordRequirements.special", {
      chars: PASSWORD_REQUIREMENTS_CONTRACT.specialChars,
    }),
    printable: t("auth.passwordRequirements.printable"),
  };

  return (
    <div className="rounded-md border border-border/60 bg-muted/30 p-3" aria-live="polite">
      <p className="mb-2 text-sm font-medium">{t("auth.passwordRequirements.title")}</p>
      <ul className="grid gap-1 text-sm sm:grid-cols-2">
        {PASSWORD_REQUIREMENTS.map(({ key }) => {
          const valid = state[key];
          const touched = password.length > 0;
          const Icon = valid ? CheckCircle2 : touched ? XCircle : Circle;
          const colorClassName = valid
            ? "text-green-600 dark:text-green-500"
            : touched
              ? "text-red-600 dark:text-red-500"
              : "text-muted-foreground";
          return (
            <li key={key} className={colorClassName} data-valid={valid}>
              <span className="inline-flex items-center gap-2">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {labels[key]}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
