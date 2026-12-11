import { ArrowRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import type { ModelAnnotationCopyConflictPolicy, ModelAnnotationField } from "@/types/api/types.gen";
import { zModelAnnotationCopyConflictPolicy, zModelAnnotationField } from "@/types/api/zod.gen";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";

export const MODEL_ANNOTATION_FIELDS = zModelAnnotationField.options;
export const MODEL_ANNOTATION_CONFLICT_POLICIES = zModelAnnotationCopyConflictPolicy.options;

export type PendingCopy = {
  sourceKey: ModelAnnotationKey;
  targetKeys: ModelAnnotationKey[];
  sourceName: string;
  targetNames: string[];
};

export type CopyFieldsConfig = {
  selectedFields: ModelAnnotationField[];
  conflictPolicy: ModelAnnotationCopyConflictPolicy;
  onFieldToggle: (field: ModelAnnotationField, checked: boolean) => void;
  onConflictPolicyChange: (policy: ModelAnnotationCopyConflictPolicy) => void;
};

type ModelTransferCopyConfirmProps = {
  pending: PendingCopy;
  fieldsConfig: CopyFieldsConfig;
  isCopying: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

export const ModelTransferCopyConfirm = ({
  pending,
  fieldsConfig,
  isCopying,
  onConfirm,
  onCancel,
}: ModelTransferCopyConfirmProps) => {
  const { selectedFields, conflictPolicy, onFieldToggle, onConflictPolicyChange } = fieldsConfig;
  const { t } = useTranslation();
  const fieldLabels = {
    alias: t("models.transfer.fields.alias"),
    notes: t("models.transfer.fields.notes"),
    label_ids: t("models.transfer.fields.label_ids"),
    favorite: t("models.transfer.fields.favorite"),
  } satisfies Record<ModelAnnotationField, string>;
  const conflictPolicyLabels = {
    merge: t("models.transfer.conflictPolicies.merge"),
    overwrite: t("models.transfer.conflictPolicies.overwrite"),
    skip: t("models.transfer.conflictPolicies.skip"),
  } satisfies Record<ModelAnnotationCopyConflictPolicy, string>;

  return (
    <Alert>
      <AlertTitle>{t("models.transfer.confirmTitle")}</AlertTitle>
      <AlertDescription>
        <div className="space-y-3">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="font-medium">{pending.sourceName}</span>
            <ArrowRight className="h-4 w-4 text-muted-foreground" />
            <span className="font-medium">
              {pending.targetNames.length === 1
                ? pending.targetNames[0]
                : t("models.transfer.targetCount", { count: pending.targetNames.length })}
            </span>
          </div>
          <p className="text-sm text-muted-foreground">{t("models.transfer.confirmDescription")}</p>
          <div className="grid gap-3 md:grid-cols-[1fr_240px]">
            <div className="space-y-2">
              <Label>{t("models.transfer.fieldsLabel")}</Label>
              <div className="grid gap-2 sm:grid-cols-2">
                {MODEL_ANNOTATION_FIELDS.map((field) => {
                  const controlName = `model-transfer-confirm-field-${field}`;
                  return (
                    <label key={field} htmlFor={controlName} className="flex items-center gap-2 text-sm">
                      <Checkbox
                        id={controlName}
                        checked={selectedFields.includes(field)}
                        onCheckedChange={(checked) => onFieldToggle(field, checked === true)}
                      />
                      {fieldLabels[field]}
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="space-y-2">
              <Label>{t("models.transfer.conflictPolicy")}</Label>
              <TypedSelect
                allowedValues={MODEL_ANNOTATION_CONFLICT_POLICIES}
                value={conflictPolicy}
                onValueChange={onConflictPolicyChange}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {MODEL_ANNOTATION_CONFLICT_POLICIES.map((policy) => (
                    <SelectItem key={policy} value={policy}>
                      {conflictPolicyLabels[policy]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </TypedSelect>
            </div>
          </div>
          <div className="flex gap-2">
            <Button type="button" size="sm" onClick={onConfirm} disabled={isCopying || selectedFields.length === 0}>
              {isCopying ? t("common.states.saving") : t("models.transfer.confirm")}
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={onCancel} disabled={isCopying}>
              {t("common.actions.cancel")}
            </Button>
          </div>
        </div>
      </AlertDescription>
    </Alert>
  );
};
