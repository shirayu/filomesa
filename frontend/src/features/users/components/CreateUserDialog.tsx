import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { FormField } from "@/components/ui/form-field";
import { ROUTES } from "@/constants/routes.gen";
import { useCreateUser } from "@/hooks/api/useUsers";
import { USER_ROLE } from "@/types/api/contracts.gen";
import type { CreateUserRequestWritable } from "@/types/api/types.gen";
import { zCreateUserRequestWritable } from "@/types/api/zod.gen";
import { UserExpirationField } from "./UserExpirationField";

interface CreateUserDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: () => void;
}

export const CreateUserDialog = ({ open, onOpenChange, onSuccess }: CreateUserDialogProps) => {
  const { t } = useTranslation();
  const createUserMutation = useCreateUser();
  const {
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { isSubmitting },
  } = useForm<CreateUserRequestWritable>({
    resolver: zodResolver(zCreateUserRequestWritable, {
      error: (issue) => {
        if (issue.code !== "too_small" || issue.input !== "") {
          return undefined;
        }
        if (issue.path?.[0] === "username") {
          return "Username is required";
        }
        if (issue.path?.[0] === "password") {
          return "Password is required";
        }
        return undefined;
      },
    }),
    defaultValues: {
      username: "",
      email: undefined,
      password: "",
      role: USER_ROLE.USER,
      expires_at: null,
    },
  });

  const expiresAt = useWatch({ control, name: "expires_at" });

  const onSubmit = (data: CreateUserRequestWritable) => {
    const userData: CreateUserRequestWritable = {
      username: data.username,
      password: data.password,
      role: data.role,
      expires_at: data.expires_at,
      ...(data.email?.trim() && { email: data.email }),
    };

    createUserMutation.mutate(userData, {
      onSuccess: () => {
        onSuccess();
        reset();
      },
    });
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
      title={t("users.create.title")}
      width="sm"
      footer={
        <ModalActions
          form="create-user-form"
          cancel={{ label: t("common.actions.cancel"), onClick: () => handleOpenChange(false) }}
          primary={{
            label: t("users.create.title"),
            loadingLabel: t("users.create.creating"),
            loading: isSubmitting || createUserMutation.isPending,
            type: "submit",
          }}
        />
      }
    >
      <form id="create-user-form" onSubmit={handleSubmit(onSubmit)}>
        <ModalFormBody>
          <ModalFormSection title={t("users.sections.account")}>
            <FormField
              control={control}
              name="username"
              type="text"
              label={t("common.labels.username")}
              requiredMessage="Username is required"
            />

            <FormField
              control={control}
              name="email"
              type="email"
              autoComplete="email"
              label={t("common.labels.email")}
              placeholder={t("common.labels.optional")}
              normalize={(value) => (value.trim() === "" ? null : value)}
            />

            <FormField
              control={control}
              name="password"
              type="password"
              label={t("common.labels.password")}
              requiredMessage="Password is required"
              autoComplete="new-password"
            />

            <FormField
              control={control}
              name="role"
              type="select"
              label={t("common.labels.role")}
              options={[
                { value: USER_ROLE.USER, label: t("common.roles.user") },
                { value: USER_ROLE.ADMIN, label: t("common.roles.admin") },
              ]}
              placeholder={t("users.create.selectRole")}
            />
          </ModalFormSection>

          <ModalFormSection title={t("users.sections.expiration")}>
            <UserExpirationField
              value={expiresAt}
              onChange={(value) => setValue("expires_at", value, { shouldDirty: true })}
              disabled={isSubmitting || createUserMutation.isPending}
            />
          </ModalFormSection>
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
