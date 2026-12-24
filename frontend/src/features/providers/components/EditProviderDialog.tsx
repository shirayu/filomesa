import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { FormModalTemplate, ModalActions, ModalFormBody } from "@/components/layout/modal-templates";
import { ROUTES } from "@/constants/routes.gen";
import { useUpdateProvider } from "@/hooks/api/useProviders";
import { useDraftDialogLifecycle } from "@/hooks/useDraftDialogLifecycle";
import type { ProviderResponse } from "@/types/api/types.gen";
import { parseDurationSeconds } from "@/types/semantic-types.gen";
import { LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";
import { buildProviderDraftModelTestRequest } from "../hooks/providerDraftModelTest";
import { useProviderModelTest } from "../hooks/useProviderModelTest";
import {
  buildChangedFieldsCollector,
  buildProviderFormValues,
  buildUpdateProviderSchema,
  getEmptyProviderFormValues,
  type UpdateProviderFormData,
} from "./EditProviderDialog.form";
import { EditProviderFormFields } from "./EditProviderFormFields";
import type { ModelTestState } from "./ProviderModelTestSection";

interface EditProviderDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  provider: ProviderResponse;
  onSuccess: (provider: ProviderResponse) => void;
}

export const EditProviderDialog = ({ open, onOpenChange, provider, onSuccess }: EditProviderDialogProps) => {
  const { t } = useTranslation();
  const providerSchema = buildUpdateProviderSchema(t("providers.validation.chunkTimeoutExceedsRequest"));
  const updateProviderMutation = useUpdateProvider();
  const [modelTestState, setModelTestState] = useState<ModelTestState>({ status: "idle" });
  const {
    control,
    handleSubmit,
    reset,
    formState: { isSubmitting },
    getValues,
  } = useForm<UpdateProviderFormData>({
    resolver: zodResolver(providerSchema),
    defaultValues: getEmptyProviderFormValues(),
  });

  const resetDraftFromSource = useCallback(() => {
    reset(buildProviderFormValues(provider));
  }, [provider, reset]);
  // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
  const resetTransientState = useCallback(() => {
    setModelTestState({ status: "idle" });
  }, []);
  const { sessionVersion, isCurrentSession, close } = useDraftDialogLifecycle({
    open,
    sessionKey: provider.id,
    resetDraftFromSource,
    resetTransientState,
    onOpenChange,
  });

  const providerType = useWatch({ control, name: "provider_type" });
  const isLlamaSwap = providerType === LLAMA_SWAP_PROVIDER_TYPE;
  const collectChangedFields = buildChangedFieldsCollector(provider);
  const watchedConnection = useWatch({
    control,
    name: ["provider_type", "base_url", "model_management_url", "api_key", "timeout_seconds"],
  });
  const { handleTestModels } = useProviderModelTest({
    open,
    sessionVersion,
    isCurrentSession,
    connection: {
      providerType: watchedConnection[0],
      baseUrl: watchedConnection[1],
      managementUrl: watchedConnection[2],
      apiKey: watchedConnection[3],
      timeoutSeconds: parseDurationSeconds(watchedConnection[4]),
    },
    buildRequest: () => {
      const draft = getValues();
      return buildProviderDraftModelTestRequest(
        {
          provider_type: draft.provider_type,
          base_url: draft.base_url,
          api_key: draft.api_key,
          timeout_seconds: parseDurationSeconds(draft.timeout_seconds),
          model_management_url: draft.model_management_url,
          stream_model_load_timeout_seconds: parseDurationSeconds(draft.stream_model_load_timeout_seconds),
        },
        provider.id,
      );
    },
    setModelTestState,
  });
  const onSubmit = (data: UpdateProviderFormData) => {
    const updateData = collectChangedFields(data);

    updateProviderMutation.mutate(
      { id: provider.id, ...updateData },
      {
        onSuccess: (savedProvider) => {
          if (!savedProvider) {
            return;
          }
          close();
          onSuccess(savedProvider);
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
      route={ROUTES.ADMIN_PROVIDERS}
      title={t("providers.edit.title")}
      width="lg"
      footer={
        <ModalActions
          form="edit-provider-form"
          cancel={{ label: t("common.actions.cancel"), onClick: () => handleOpenChange(false) }}
          primary={{
            label: t("providers.actions.update"),
            loadingLabel: t("common.states.saving"),
            loading: isSubmitting || updateProviderMutation.isPending,
            type: "submit",
          }}
        />
      }
    >
      <form id="edit-provider-form" autoComplete="off" onSubmit={handleSubmit(onSubmit)}>
        <ModalFormBody density="compact">
          <EditProviderFormFields
            control={control}
            provider={provider}
            isLlamaSwap={isLlamaSwap}
            modelTestState={modelTestState}
            onTestModels={handleTestModels}
          />
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
