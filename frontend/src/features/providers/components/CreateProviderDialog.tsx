import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { ROUTES } from "@/constants/routes.gen";
import { useCreateProvider } from "@/hooks/api/useProviders";
import { useDraftDialogLifecycle } from "@/hooks/useDraftDialogLifecycle";
import { PROVIDER_DEFAULTS, type ProviderType, RESERVED_PROVIDER_IDS } from "@/types/api/contracts.gen";
import type { CreateProviderRequestWritable, ProviderResponse } from "@/types/api/types.gen";
import { parseDurationSeconds, parseProviderId } from "@/types/semantic-types.gen";
import { buildProviderOptions, getProviderPreset, LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";
import { buildProviderDraftModelTestRequest } from "../hooks/providerDraftModelTest";
import { useProviderModelTest } from "../hooks/useProviderModelTest";
import {
  type CreateProviderFormData,
  type CreateProviderFormInput,
  createProviderSchema,
} from "./CreateProviderDialog.form";
import { CreateProviderFormFields } from "./CreateProviderFormFields";
import { type ModelTestState, ProviderConnectionCheckSection } from "./ProviderModelTestSection";

interface CreateProviderDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: (provider: ProviderResponse) => void;
}

export const CreateProviderDialog = ({ open, onOpenChange, onSuccess }: CreateProviderDialogProps) => {
  const { t } = useTranslation();
  const providerSchema = createProviderSchema(
    t("providers.validation.chunkTimeoutExceedsRequest"),
    t("providers.validation.providerTypeRequired"),
  );
  const createProviderMutation = useCreateProvider();
  const [modelTestState, setModelTestState] = useState<ModelTestState>({ status: "idle" });
  const {
    control,
    handleSubmit,
    reset,
    setValue,
    getValues,
    formState: { isSubmitting },
  } = useForm<CreateProviderFormInput, unknown, CreateProviderFormData>({
    resolver: zodResolver(providerSchema),
    defaultValues: {
      id: "",
      name: "",
      provider_type: null,
      base_url: "",
      api_key: "",
      timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.timeout_seconds),
      stream_first_token_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_first_token_timeout_seconds),
      stream_inter_chunk_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_inter_chunk_timeout_seconds),
      stream_model_load_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_model_load_timeout_seconds),
      model_management_url: "",
      is_active: PROVIDER_DEFAULTS.is_active,
    },
  });

  // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
  const resetTransientState = useCallback(() => {
    setModelTestState({ status: "idle" });
  }, []);
  const { sessionVersion, isCurrentSession, close } = useDraftDialogLifecycle({
    open,
    sessionKey: "create-provider",
    resetDraftFromSource: reset,
    resetTransientState,
    onOpenChange,
  });

  const onSubmit = (data: CreateProviderFormData) => {
    if (RESERVED_PROVIDER_IDS.includes(data.id)) {
      return;
    }

    const providerData: CreateProviderRequestWritable = {
      id: parseProviderId(data.id),
      name: data.name,
      provider_type: data.provider_type,
      base_url: data.base_url,
      timeout_seconds: parseDurationSeconds(data.timeout_seconds),
      stream_first_token_timeout_seconds: parseDurationSeconds(data.stream_first_token_timeout_seconds),
      stream_inter_chunk_timeout_seconds: parseDurationSeconds(data.stream_inter_chunk_timeout_seconds),
      is_active: data.is_active,
      ...(data.provider_type === LLAMA_SWAP_PROVIDER_TYPE && {
        stream_model_load_timeout_seconds: parseDurationSeconds(data.stream_model_load_timeout_seconds),
      }),
      ...(data.api_key?.trim() && { api_key: data.api_key }),
      ...(data.model_management_url?.trim() && { model_management_url: data.model_management_url }),
    };

    createProviderMutation.mutate(providerData, {
      onSuccess: (savedProvider) => {
        if (!savedProvider) {
          return;
        }
        close();
        onSuccess(savedProvider);
      },
    });
  };

  const handleOpenChange = (newOpen: boolean) => {
    if (newOpen) {
      onOpenChange(true);
      return;
    }
    close();
  };

  const providerType = useWatch({ control, name: "provider_type" });
  const isLlamaSwap = providerType === LLAMA_SWAP_PROVIDER_TYPE;
  const presetUrl = providerType ? getProviderPreset(providerType)?.baseUrl : undefined;
  const providerOptions: { value: ProviderType; label: string }[] = buildProviderOptions({
    openaiCompatible: t("providers.providerTypes.openaiCompatible"),
    llamaSwap: t("providers.providerTypes.llamaSwap"),
    llamaCpp: t("providers.providerTypes.llamaCpp"),
  });
  const watchedConnection = useWatch({
    control,
    name: ["provider_type", "base_url", "model_management_url", "api_key", "timeout_seconds"],
  });
  const { handleTestModels } = useProviderModelTest({
    open,
    sessionVersion,
    isCurrentSession,
    connection: {
      providerType: watchedConnection[0] ?? "",
      baseUrl: watchedConnection[1],
      managementUrl: watchedConnection[2],
      apiKey: watchedConnection[3],
      timeoutSeconds: parseDurationSeconds(watchedConnection[4]),
    },
    buildRequest: () => {
      const draft = getValues();
      if (!draft.provider_type) {
        throw new Error(t("providers.validation.providerTypeRequired"));
      }
      return buildProviderDraftModelTestRequest({
        provider_type: draft.provider_type,
        base_url: draft.base_url,
        api_key: draft.api_key,
        timeout_seconds: parseDurationSeconds(draft.timeout_seconds),
        model_management_url: draft.model_management_url,
        stream_model_load_timeout_seconds: parseDurationSeconds(draft.stream_model_load_timeout_seconds),
      });
    },
    setModelTestState,
  });

  return (
    <FormModalTemplate
      open={open}
      onOpenChange={handleOpenChange}
      route={ROUTES.ADMIN_PROVIDERS}
      title={t("providers.create.title")}
      width="lg"
      footer={
        <ModalActions
          form="create-provider-form"
          cancel={{ label: t("common.actions.cancel"), onClick: () => handleOpenChange(false) }}
          primary={{
            label: t("providers.actions.create"),
            loadingLabel: t("common.states.saving"),
            loading: isSubmitting || createProviderMutation.isPending,
            type: "submit",
          }}
        />
      }
    >
      <form id="create-provider-form" autoComplete="off" onSubmit={handleSubmit(onSubmit)}>
        <ModalFormBody>
          <CreateProviderFormFields
            control={control}
            setValue={setValue}
            providerOptions={providerOptions}
            presetUrl={presetUrl}
            isLlamaSwap={isLlamaSwap}
          />

          <ModalFormSection title={t("providers.connectionCheck.title")}>
            <ProviderConnectionCheckSection
              modelTestState={modelTestState}
              onTestModels={handleTestModels}
              disabled={!providerType}
              labels={{
                running: t("providers.connectionCheck.running"),
                testModels: t("providers.actions.testModels"),
                retry: t("providers.connectionCheck.retry"),
                resultCount: (count) => t("providers.connectionCheck.resultCount", { count }),
                empty: t("providers.connectionCheck.empty"),
                partial: (count, warningCount) => t("providers.connectionCheck.partial", { count, warningCount }),
              }}
            />
          </ModalFormSection>
        </ModalFormBody>
      </form>
    </FormModalTemplate>
  );
};
