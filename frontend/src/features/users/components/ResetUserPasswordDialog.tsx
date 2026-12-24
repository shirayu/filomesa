import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { PasswordRequirements } from "@/components/auth/PasswordRequirements";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { FormField } from "@/components/ui/form-field";
import { ROUTES } from "@/constants/routes.gen";
import { useResetUserPassword } from "@/hooks/api/useUsers";
import type { ResetUserPasswordRequest, UserResponse } from "@/types/api/types.gen";
import { zResetUserPasswordRequest } from "@/types/api/zod.gen";

interface ResetUserPasswordDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  user: UserResponse;
  onSuccess: () => void;
}

type ResetUserPasswordFormValues = ResetUserPasswordRequest & {
  confirm_password: string;
};

export const ResetUserPasswordDialog = ({ open, onOpenChange, user, onSuccess }: ResetUserPasswordDialogProps) => {
  const { t } = useTranslation();
  const resetPasswordMutation = useResetUserPassword();
  const formSchema = zResetUserPasswordRequest
    .extend({
      confirm_password: z.string().min(1, t("users.reset.validation.confirmPasswordRequired")),
    })
    .refine((data) => data.password === data.confirm_password, {
      message: t("users.reset.validation.passwordMismatch"),
      path: ["confirm_password"],
    });
  const {
    control,
    handleSubmit,
    reset,
    formState: { isSubmitting, isValid },
  } = useForm<ResetUserPasswordFormValues>({
    resolver: zodResolver(formSchema),
    mode: "onChange",
    defaultValues: {
      password: "",
      confirm_password: "",
    },
  });
  const password = useWatch({ control, name: "password" });

  useEffect(() => {
    if (open) {
      // lint: form-reset-effect-exempt - opening the dialog starts a fresh credential entry session
      reset({ password: "", confirm_password: "" });
    }
  }, [open, reset]);

  const onSubmit = ({ password: newPassword }: ResetUserPasswordFormValues) => {
    if (!user.id) {
      return;
    }

    const payload: ResetUserPasswordRequest = { password: newPassword };
    resetPasswordMutation.mutate(
      { id: user.id, ...payload },
      {
        onSuccess: () => {
          onSuccess();
          reset();
        },
      },
    );
  };

  const handleOpenChange = (newOpen: boolean) => {
    if (!newOpen) {
      reset();
    }
    onOpenChange(newOpen);
  };

  return (
    <FormModalTemplate
      open={open}
      onOpenChange={handleOpenChange}
      route={ROUTES.ADMIN_USERS}
      title={t("users.reset.title")}
      description={t("users.reset.description", { username: user.username })}
      width="md"
      footer={
        <ModalActions
          form="reset-user-password-form"
          cancel={{ label: t("common.actions.cancel"), onClick: () => handleOpenChange(false) }}
          primary={{
            label: t("users.reset.submit"),
            loadingLabel: t("users.reset.resetting"),
            loading: isSubmitting || resetPasswordMutation.isPending,
            disabled: !isValid,
            type: "submit",
          }}
        />
      }
    >
      <form id="reset-user-password-form" onSubmit={handleSubmit(onSubmit)}>
        <ModalFormBody>
          <ModalFormSection>
            <PasswordRequirements password={password ?? ""} />

            <FormField
              control={control}
              name="password"
              type="password"
              label={t("common.labels.password")}
              autoComplete="new-password"
              requiredMessage={t("users.reset.validation.passwordRequired")}
              hideErrorMessage
            />

            <FormField
              control={control}
              name="confirm_password"
              type="password"
              label={t("users.reset.confirmPassword")}
              autoComplete="new-password"
              requiredMessage={t("users.reset.validation.confirmPasswordRequired")}
            />
          </ModalFormSection>
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
