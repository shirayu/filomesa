import type { Control } from "react-hook-form";
import { Controller } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { ModalFormSection, ModalReadOnlyField } from "@/components/layout/modal-templates";
import { Badge } from "@/components/ui/badge";
import { FormField } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import type { ProviderResponse } from "@/types/api/types.gen";
import { buildProviderOptions } from "@/utils/providerPresets";
import type { UpdateProviderFormData } from "./EditProviderDialog.form";
import { type ModelTestState, ProviderConnectionCheckSection } from "./ProviderModelTestSection";

interface EditProviderFormFieldsProps {
  control: Control<UpdateProviderFormData>;
  provider: ProviderResponse;
  isLlamaSwap: boolean;
  modelTestState: ModelTestState;
  onTestModels: () => Promise<void>;
}

export const EditProviderFormFields = ({
  control,
  provider,
  isLlamaSwap,
  modelTestState,
  onTestModels,
}: EditProviderFormFieldsProps) => {
  const { t } = useTranslation();
  const providerOptions = buildProviderOptions({
    openaiCompatible: t("providers.providerTypes.openaiCompatible"),
    llamaSwap: t("providers.providerTypes.llamaSwap"),
    llamaCpp: t("providers.providerTypes.llamaCpp"),
  });

  return (
    <>
      <ModalFormSection title={t("providers.sections.configuration")}>
        <ModalReadOnlyField
          id="provider-id"
          label={t("providers.fields.id")}
          value={provider.id}
          description={t("providers.fields.idImmutable")}
          descriptionClassName={SURFACE_LAYOUT.settingsField.helpDestructive}
        />

        <FormField
          control={control}
          name="name"
          type="text"
          label={t("providers.fields.name")}
          requiredMessage={t("providers.validation.nameRequired")}
        />

        <FormField
          control={control}
          name="provider_type"
          type="select"
          label={t("providers.fields.type")}
          options={providerOptions}
        />

        <FormField
          control={control}
          name="base_url"
          type="text"
          label={t("providers.fields.baseUrl")}
          requiredMessage={t("providers.validation.baseUrlRequired")}
        />

        <FormField
          control={control}
          name="api_key"
          type="text"
          label={t("providers.fields.apiKey")}
          placeholder={t("providers.fields.apiKeyPlaceholder")}
          autoComplete="off"
        />

        <FormField
          control={control}
          name="timeout_seconds"
          type="number"
          label={t("providers.fields.timeout_seconds")}
        />

        <FormField
          control={control}
          name="stream_first_token_timeout_seconds"
          type="number"
          label={t("providers.fields.streamFirstTokenTimeoutSeconds")}
        />

        <FormField
          control={control}
          name="stream_inter_chunk_timeout_seconds"
          type="number"
          label={t("providers.fields.streamInterChunkTimeoutSeconds")}
        />

        <p className="text-sm text-muted-foreground">{t("providers.applyTiming")}</p>

        <Controller
          control={control}
          name="is_active"
          render={({ field }) => (
            <div className={cn(SURFACE_LAYOUT.settingsField.formRow, "border-b-0 px-0 py-0")}>
              <Label htmlFor="provider-is-active" className={SURFACE_LAYOUT.settingsField.formKey}>
                {t("providers.columns.status")}
              </Label>
              <div className="flex min-w-0 items-center gap-3">
                <Switch
                  id="provider-is-active"
                  name={field.name}
                  checked={field.value}
                  onCheckedChange={field.onChange}
                  onBlur={field.onBlur}
                  aria-label={t("providers.fields.isActive")}
                />
                <Badge variant={field.value ? "default" : "outline"}>
                  {field.value ? t("common.status.active") : t("common.status.inactive")}
                </Badge>
              </div>
            </div>
          )}
        />
      </ModalFormSection>

      {isLlamaSwap && (
        <ModalFormSection title={t("providers.llamaSwapFields.title")}>
          <FormField
            control={control}
            name="stream_model_load_timeout_seconds"
            type="number"
            label={t("providers.fields.streamModelLoadTimeoutSeconds")}
          />
          <FormField
            control={control}
            name="model_management_url"
            type="text"
            label={t("providers.fields.modelManagementUrl")}
            placeholder={t("common.labels.optional")}
          />
        </ModalFormSection>
      )}

      <ModalFormSection title={t("providers.connectionCheck.title")}>
        <ProviderConnectionCheckSection
          modelTestState={modelTestState}
          onTestModels={onTestModels}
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
    </>
  );
};
