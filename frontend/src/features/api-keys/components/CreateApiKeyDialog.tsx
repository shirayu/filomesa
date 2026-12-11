import { useCallback, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import type { z } from "zod";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ROUTES } from "@/constants/routes.gen";
import { useCreateApiKeyForm } from "@/features/api-keys/hooks/useCreateApiKeyForm";
import type { createApiKeySchema } from "@/features/api-keys/utils/validation";
import { useApiKeyScopes } from "@/hooks/api/useApiKeys";
import { useDraftDialogLifecycle } from "@/hooks/useDraftDialogLifecycle";
import { useDateTime } from "@/lib/datetime";
import type { UserRole } from "@/types/api/contracts.gen";
import { ApiKeyScopeSelector } from "./ApiKeyScopeSelector";
import { ApiKeySuccessDialog } from "./ApiKeySuccessDialog";

type CreateApiKeyFormData = z.infer<typeof createApiKeySchema>;

interface CreateApiKeyDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess?: () => void;
}

export const CreateApiKeyDialog = ({ open, onOpenChange, onSuccess }: CreateApiKeyDialogProps) => {
  const { t } = useTranslation();
  const [createdApiKey, setCreatedApiKey] = useState<string | null>(null);
  const [selectedScope, setSelectedScope] = useState<UserRole | null>(null);
  const { data: scopesData } = useApiKeyScopes({ enabled: open && !createdApiKey });
  const { toInputValue } = useDateTime();

  // lint: primitive-type-exempt - DOM control identifier
  const nameId = useId();
  // lint: primitive-type-exempt - DOM control identifier
  const expiresAtId = useId();

  const { form, mutation, handleSubmit, setExpirationInput, resetForm } = useCreateApiKeyForm({
    onSuccess: (apiKey) => {
      setCreatedApiKey(apiKey);
    },
  });

  const resetTransientState = useCallback(() => {
    setCreatedApiKey(null);
    setSelectedScope(null);
  }, []);
  const { close } = useDraftDialogLifecycle({
    open,
    sessionKey: "create-api-key",
    resetDraftFromSource: resetForm,
    resetTransientState,
    onOpenChange,
  });

  const handleDismiss = () => {
    close();
  };

  const handleSuccessClose = () => {
    if (close()) {
      onSuccess?.();
    }
  };

  const handleOpenChange = (newOpen: boolean) => {
    if (newOpen) {
      onOpenChange(true);
      return;
    }
    handleDismiss();
  };

  const handleFormSubmit = (data: CreateApiKeyFormData) => {
    handleSubmit(data, selectedScope);
  };

  if (createdApiKey) {
    return <ApiKeySuccessDialog open={open} onClose={handleSuccessClose} apiKey={createdApiKey} />;
  }

  return (
    <FormModalTemplate
      open={open}
      onOpenChange={handleOpenChange}
      route={ROUTES.ADMIN_API_KEYS}
      title={t("apiKeys.create.title")}
      width="sm"
      footer={
        <ModalActions
          form="api-key-create-form"
          cancel={{
            label: t("common.actions.cancel"),
            onClick: () => handleOpenChange(false),
          }}
          primary={{
            label: t("common.actions.save"),
            loadingLabel: t("common.states.saving"),
            loading: mutation.isPending,
            type: "submit",
          }}
        />
      }
    >
      <form id="api-key-create-form" onSubmit={form.handleSubmit(handleFormSubmit)} data-testid="api-key-create-form">
        <ModalFormBody>
          <ModalFormSection title={t("apiKeys.create.sections.details")}>
            <div className="space-y-2">
              <Label htmlFor={nameId}>
                {t("apiKeys.create.form.name")}
                <span className="text-red-500 ml-1">*</span>
              </Label>
              <Input
                id={nameId}
                {...form.register("name")}
                placeholder={t("apiKeys.create.form.namePlaceholder")}
                disabled={mutation.isPending}
                data-testid="api-key-create-name-input"
              />
              {form.formState.errors.name && (
                <p className="text-sm text-red-600">{form.formState.errors.name.message}</p>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor={expiresAtId}>{t("apiKeys.create.form.expiresAt")}</Label>
              <Input
                id={expiresAtId}
                type="datetime-local"
                value={form.watch("expires_at") ? toInputValue(form.watch("expires_at")!) : ""}
                onChange={(event) => setExpirationInput(event.target.value)}
                placeholder={t("apiKeys.create.form.expiresAtPlaceholder")}
                disabled={mutation.isPending}
              />
              {form.formState.errors.expires_at && (
                <p className="text-sm text-red-600">{form.formState.errors.expires_at.message}</p>
              )}
            </div>
          </ModalFormSection>

          <ModalFormSection title={t("apiKeys.create.sections.scopes")}>
            <ApiKeyScopeSelector
              selectedScope={selectedScope}
              onScopeChange={setSelectedScope}
              scopes={scopesData?.scopes}
              disabled={mutation.isPending}
              showValidationError={!selectedScope}
            />
          </ModalFormSection>
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
