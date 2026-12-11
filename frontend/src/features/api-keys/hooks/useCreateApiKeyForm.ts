import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import type { z } from "zod";
import type { createApiKeySchema } from "@/features/api-keys/utils/validation";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useCreateApiKey } from "@/hooks/api/useApiKeys";
import { useDateTime } from "@/lib/datetime";
import { USER_ROLE, type UserRole } from "@/types/api/contracts.gen";

type CreateApiKeyFormData = z.infer<typeof createApiKeySchema>;

interface UseCreateApiKeyFormOptions {
  onSuccess?: (apiKey: string) => void;
}

interface UseCreateApiKeyFormReturn {
  form: ReturnType<typeof useForm<CreateApiKeyFormData>>;
  mutation: ReturnType<typeof useCreateApiKey>;
  handleSubmit: (data: CreateApiKeyFormData, selectedScope: UserRole | null) => void;
  setExpirationInput: (value: string) => void;
  resetForm: () => void;
}

export const useCreateApiKeyForm = ({ onSuccess }: UseCreateApiKeyFormOptions = {}): UseCreateApiKeyFormReturn => {
  const { t } = useTranslation();
  const mutation = useCreateApiKey();
  const { handleError } = useApiErrorHandler("auth");
  const { fromInputValue } = useDateTime();

  const form = useForm<CreateApiKeyFormData>({
    defaultValues: {
      name: "",
      scope: USER_ROLE.USER,
      expires_at: null,
    },
  });

  const handleSubmit = (data: CreateApiKeyFormData, selectedScope: UserRole | null) => {
    if (!selectedScope) {
      handleError(null, t("apiKeys.create.form.scopeRequired"));
      return;
    }

    const apiKeyData: CreateApiKeyFormData = {
      name: data.name,
      scope: selectedScope,
      expires_at: data.expires_at,
    };

    mutation.mutate(apiKeyData, {
      onSuccess: (response) => {
        if (response?.api_key) {
          onSuccess?.(response.api_key);
        }
      },
    });
  };

  const setExpirationInput = (value: string) => {
    if (value) {
      const isoDate = fromInputValue(value);
      form.setValue("expires_at", isoDate);
    } else {
      form.setValue("expires_at", null);
    }
  };

  const resetForm = () => {
    form.reset();
  };

  return {
    form,
    mutation,
    handleSubmit,
    setExpirationInput,
    resetForm,
  };
};
