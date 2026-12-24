import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { FormField } from "@/components/ui/form-field";
import { ROUTES } from "@/constants/routes.gen";
import { useUpdateUser } from "@/hooks/api/useUsers";
import { useDraftDialogLifecycle } from "@/hooks/useDraftDialogLifecycle";
import { USER_ROLE } from "@/types/api/contracts.gen";
import type { AdminUserResponse, UpdateUserRequest } from "@/types/api/types.gen";
import { zUpdateUserRequest } from "@/types/api/zod.gen";
import { UserExpirationField } from "./UserExpirationField";

interface EditUserDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  user: AdminUserResponse;
  onSuccess: () => void;
}

const buildUserFormValues = (user: AdminUserResponse): UpdateUserRequest => ({
  username: user.username,
  email: user.email ?? null,
  role: user.role,
  is_active: user.is_active,
  expires_at: user.expires_at,
});

export const EditUserDialog = ({ open, onOpenChange, user, onSuccess }: EditUserDialogProps) => {
  const { t } = useTranslation();
  const updateUserMutation = useUpdateUser();
  const {
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { isSubmitting },
  } = useForm<UpdateUserRequest>({
    resolver: zodResolver(zUpdateUserRequest),
    defaultValues: {
      username: null,
      email: null,
      role: null,
      is_active: null,
    },
  });

  const resetDraftFromSource = useCallback(() => {
    reset(buildUserFormValues(user));
  }, [reset, user]);
  const resetTransientState = useCallback(() => {}, []);
  const { close } = useDraftDialogLifecycle({
    open,
    sessionKey: user.id,
    resetDraftFromSource,
    resetTransientState,
    onOpenChange,
  });
  const expiresAt = useWatch({ control, name: "expires_at" });

  const hasUsernameChanged = (data: UpdateUserRequest): boolean => {
    return Boolean(data.username && data.username !== user.username);
  };

  const hasEmailChanged = (data: UpdateUserRequest): boolean => {
    return data.email !== (user.email ?? null);
  };

  const hasRoleChanged = (data: UpdateUserRequest): boolean => {
    return Boolean(data.role && data.role !== user.role);
  };

  const hasActiveStatusChanged = (data: UpdateUserRequest): boolean => {
    return data.is_active !== undefined && data.is_active !== user.is_active;
  };

  const hasExpirationChanged = (data: UpdateUserRequest): boolean => {
    return data.expires_at !== user.expires_at;
  };

  const normalizeFieldValue = <T,>(value: T | null | undefined): T | undefined => {
    return value ?? undefined;
  };

  const normalizeEmailValue = (email: string | null | undefined): string | undefined => {
    return email?.trim() ? email : undefined;
  };

  const collectChangedFields = (data: UpdateUserRequest) => {
    return {
      ...(hasUsernameChanged(data) && { username: normalizeFieldValue(data.username) }),
      ...(hasEmailChanged(data) && { email: normalizeEmailValue(data.email) }),
      ...(hasRoleChanged(data) && { role: normalizeFieldValue(data.role) }),
      ...(hasActiveStatusChanged(data) && { is_active: normalizeFieldValue(data.is_active) }),
      ...(hasExpirationChanged(data) && { expires_at: data.expires_at }),
    };
  };

  const onSubmit = (data: UpdateUserRequest) => {
    if (!user.id) {
      return;
    }

    const updateData = collectChangedFields(data);

    updateUserMutation.mutate(
      { id: user.id, ...updateData },
      {
        onSuccess: () => {
          close();
          onSuccess();
        },
      },
    );
  };

  const handleOpenChange = (newOpen: boolean) => {
    if (newOpen) {
      onOpenChange(true);
      return;
    }
    close();
  };

  return (
    <FormModalTemplate
      open={open}
      onOpenChange={handleOpenChange}
      route={ROUTES.ADMIN_USERS}
      title={t("users.edit.title")}
      width="sm"
      footer={
        <ModalActions
          form="edit-user-form"
          cancel={{ label: t("common.actions.cancel"), onClick: () => handleOpenChange(false) }}
          primary={{
            label: t("users.edit.submit"),
            loadingLabel: t("users.edit.updating"),
            loading: isSubmitting || updateUserMutation.isPending,
            type: "submit",
          }}
        />
      }
    >
      <form id="edit-user-form" onSubmit={handleSubmit(onSubmit)}>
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
            />

            <FormField control={control} name="is_active" type="checkbox" label={t("common.status.active")} />
          </ModalFormSection>

          <ModalFormSection title={t("users.sections.expiration")}>
            <UserExpirationField
              value={expiresAt}
              onChange={(value) => setValue("expires_at", value, { shouldDirty: true })}
              clearable
              disabled={isSubmitting || updateUserMutation.isPending}
            />
          </ModalFormSection>
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
