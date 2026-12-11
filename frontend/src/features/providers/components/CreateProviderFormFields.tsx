import { type Control, Controller, type UseFormSetValue } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { ModalFormSection } from "@/components/layout/modal-templates";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { cn } from "@/lib/utils";
import type { ProviderType } from "@/types/api/contracts.gen";
import type { CreateProviderFormData, CreateProviderFormInput } from "./CreateProviderDialog.form";

interface CreateProviderFormFieldsProps {
  control: Control<CreateProviderFormInput, unknown, CreateProviderFormData>;
  setValue: UseFormSetValue<CreateProviderFormInput>;
  providerOptions: { value: ProviderType; label: string }[];
  presetUrl: string | undefined;
  isLlamaSwap: boolean;
}

export const CreateProviderFormFields = ({
  control,
  setValue,
  providerOptions,
  presetUrl,
  isLlamaSwap,
}: CreateProviderFormFieldsProps) => {
  const { t } = useTranslation();

  return (
    <>
      <ModalFormSection title={t("providers.sections.configuration")}>
        <FormField
          control={control}
          name="id"
          type="text"
          autoComplete="off"
          label={t("providers.fields.id")}
          description={t("providers.fields.idImmutable")}
          descriptionClassName={SURFACE_LAYOUT.settingsField.helpDestructive}
          placeholder={t("providers.placeholders.id")}
          requiredMessage={t("providers.validation.idRequired")}
        />

        <FormField
          control={control}
          name="name"
          type="text"
          label={t("providers.fields.name")}
          placeholder={t("providers.placeholders.name")}
          requiredMessage={t("providers.validation.nameRequired")}
        />

        <Controller
          control={control}
          name="provider_type"
          render={({ field, fieldState }) => (
            <div className={cn(SURFACE_LAYOUT.settingsField.formRow, "border-b-0 px-0 py-0")}>
              <Label id="create-provider-type-label" className={SURFACE_LAYOUT.settingsField.formKey}>
                {t("providers.fields.type")}
                <span className="ml-1 text-red-500">*</span>
              </Label>
              <div className={cn(SURFACE_LAYOUT.settingsField.formValue, "space-y-2")}>
                <RadioGroup
                  aria-labelledby="create-provider-type-label"
                  aria-invalid={fieldState.invalid}
                  aria-required="true"
                  value={field.value}
                  onValueChange={(value) => {
                    const option = providerOptions.find((candidate) => candidate.value === value);
                    if (option) field.onChange(option.value);
                  }}
                  className="grid w-full min-w-0 gap-2"
                >
                  {providerOptions.map((option) => {
                    // lint: closed-contract-boundary-exempt - RadioGroupItem value prop is a plain HTML input string-typed API
                    const optionValue: string = option.value;
                    return (
                      <Label
                        key={option.value}
                        htmlFor={`create-provider-type-${option.value}`}
                        className="flex min-w-0 cursor-pointer items-center gap-3 rounded-md border border-border p-3 font-normal hover:bg-muted/50"
                      >
                        <RadioGroupItem id={`create-provider-type-${option.value}`} value={optionValue} />
                        <span className="text-sm">{option.label}</span>
                      </Label>
                    );
                  })}
                </RadioGroup>
                {fieldState.error && (
                  <p className="text-xs text-destructive" role="alert">
                    {fieldState.error.message}
                  </p>
                )}
              </div>
            </div>
          )}
        />

        <FormField
          control={control}
          name="base_url"
          type="text"
          label={t("providers.fields.baseUrl")}
          placeholder={t("providers.placeholders.baseUrl")}
          requiredMessage={t("providers.validation.baseUrlRequired")}
        />
        <div className="flex justify-end">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!presetUrl}
            onClick={() =>
              presetUrl
                ? setValue("base_url", presetUrl, {
                    shouldDirty: true,
                    shouldValidate: true,
                  })
                : undefined
            }
          >
            {t("providers.baseUrlPresets.quickFill")}
          </Button>
        </div>

        <FormField
          control={control}
          name="api_key"
          type="text"
          label={t("providers.fields.apiKey")}
          placeholder={t("common.labels.optional")}
          autoComplete="off"
        />

        <FormField
          control={control}
          name="timeout_seconds"
          type="number"
          label={t("providers.fields.timeout_seconds")}
          placeholder="30"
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

        <FormField control={control} name="is_active" type="checkbox" label={t("providers.fields.isActive")} />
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
    </>
  );
};
