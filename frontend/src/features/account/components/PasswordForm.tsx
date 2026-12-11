import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { PasswordRequirements } from "@/components/auth/PasswordRequirements";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { useChangePassword } from "@/hooks/api/useAccount";
import { useAuth } from "@/hooks/auth/useAuth";
import type { ChangePasswordRequest } from "@/types/api/types.gen";
import { zChangePasswordRequest } from "@/types/api/zod.gen";

const passwordFormSchema = zChangePasswordRequest
  .extend({ confirm_password: z.string() })
  .refine((data) => data.new_password === data.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });

type PasswordFormValues = z.infer<typeof passwordFormSchema>;

export function PasswordForm() {
  const { t } = useTranslation();
  const { completeLocalLogout } = useAuth();
  const changePasswordMutation = useChangePassword();
  const {
    control,
    handleSubmit,
    reset,
    formState: { isValid },
  } = useForm<PasswordFormValues>({
    resolver: zodResolver(passwordFormSchema),
    mode: "onChange",
    defaultValues: {
      current_password: "",
      new_password: "",
      confirm_password: "",
    },
  });
  const newPassword = useWatch({ control, name: "new_password" });

  const onSubmit = ({ current_password, new_password }: PasswordFormValues) => {
    const payload: ChangePasswordRequest = { current_password, new_password };
    changePasswordMutation.mutate(payload, {
      onSuccess: () => {
        reset();
        completeLocalLogout();
      },
    });
  };

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <FormField
        control={control}
        name="current_password"
        type="password"
        label={t("userSettings.account.fields.currentPassword")}
        autoComplete="current-password"
        requiredMessage={t("userSettings.account.validation.currentPasswordRequired")}
      />
      <PasswordRequirements password={newPassword ?? ""} />
      <FormField
        control={control}
        name="new_password"
        type="password"
        label={t("userSettings.account.fields.newPassword")}
        autoComplete="new-password"
        requiredMessage={t("userSettings.account.validation.newPasswordRequired")}
        hideErrorMessage
      />
      <FormField
        control={control}
        name="confirm_password"
        type="password"
        label={t("userSettings.account.fields.confirmPassword")}
        autoComplete="new-password"
        requiredMessage={t("userSettings.account.validation.confirmPasswordRequired")}
      />
      <p className="text-sm text-muted-foreground">{t("userSettings.account.password.apiKeysInvalidated")}</p>
      <div className="flex justify-end">
        <Button type="submit" disabled={!isValid || changePasswordMutation.isPending}>
          {changePasswordMutation.isPending
            ? t("common.states.saving")
            : t("userSettings.account.actions.changePassword")}
        </Button>
      </div>
    </form>
  );
}
