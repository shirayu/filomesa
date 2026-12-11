import { useTranslation } from "react-i18next";
import { VList } from "virtua";
import { SECTION_HEADING } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import { type ModelAnnotationKey, parseModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import {
  type CopyFieldsConfig,
  MODEL_ANNOTATION_CONFLICT_POLICIES,
  MODEL_ANNOTATION_FIELDS,
} from "./ModelTransferCopyConfirm";

const itemLabel = (item: ModelCatalogViewItem, savedOnlyLabel: string, activeLabel: string): string => {
  const state = item.available ? activeLabel : savedOnlyLabel;
  return `${item.displayName} (${state})`;
};

export type TargetPickerState = {
  activeTargetItems: ModelCatalogViewItem[];
  selectedTargetKeys: Set<ModelAnnotationKey>;
  selectedTargetCount: number;
  targetFilter: string;
  targetListKey: string;
  onTargetFilterChange: (value: string) => void;
  onToggleTarget: (key: ModelAnnotationKey, checked: boolean) => void;
};

type ManualCopySectionProps = {
  annotatedItems: ModelCatalogViewItem[];
  sourceKey: ModelAnnotationKey | null;
  targetPicker: TargetPickerState;
  fieldsConfig: CopyFieldsConfig;
  onSourceChange: (key: ModelAnnotationKey) => void;
  onReview: () => void;
};

export const ManualCopySection = ({
  annotatedItems,
  sourceKey,
  targetPicker,
  fieldsConfig,
  onSourceChange,
  onReview,
}: ManualCopySectionProps) => {
  const {
    activeTargetItems,
    selectedTargetKeys,
    selectedTargetCount,
    targetFilter,
    targetListKey,
    onTargetFilterChange,
    onToggleTarget,
  } = targetPicker;
  const { selectedFields, conflictPolicy, onFieldToggle, onConflictPolicyChange } = fieldsConfig;
  const { t } = useTranslation();
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const sourceSelectValue: string = sourceKey ?? "";

  return (
    <section className="space-y-3 rounded-md border border-border p-4">
      <div>
        <h3 className={SECTION_HEADING.h3.text}>{t("models.transfer.manualTitle")}</h3>
        <p className="text-sm text-muted-foreground">{t("models.transfer.manualDescription")}</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] xl:items-start">
        <div className="space-y-2">
          <Label>{t("models.transfer.source")}</Label>
          <Select value={sourceSelectValue} onValueChange={(value) => onSourceChange(parseModelAnnotationKey(value))}>
            <SelectTrigger>
              <SelectValue placeholder={t("models.transfer.selectSource")} />
            </SelectTrigger>
            <SelectContent>
              {annotatedItems.map((item) => {
                // lint: closed-contract-boundary-exempt - Radix SelectItem value prop is a third-party string-typed API
                const optionValue: string = item.canonicalModelKey;
                return (
                  <SelectItem key={item.canonicalModelKey} value={optionValue}>
                    {itemLabel(item, t("models.transfer.savedOnly"), t("models.transfer.active"))}
                  </SelectItem>
                );
              })}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="model-transfer-target-search">{t("models.transfer.destination")}</Label>
          <ClearableSearchInput
            id="model-transfer-target-search"
            value={targetFilter}
            onValueChange={onTargetFilterChange}
            placeholder={t("models.transfer.searchDestination")}
          />
          <div className="h-56 rounded-md border border-border p-2">
            {activeTargetItems.length === 0 ? (
              <p className="px-1 py-2 text-sm text-muted-foreground">{t("models.transfer.noTargets")}</p>
            ) : (
              <VList
                key={targetListKey}
                data={activeTargetItems}
                className="h-full overflow-y-auto"
                data-testid="model-transfer-target-scroll-owner"
                ssrCount={Math.min(activeTargetItems.length, 20)}
              >
                {(item) => {
                  const controlName = `model-transfer-target-${encodeURIComponent(item.canonicalModelKey)}`;
                  return (
                    <label
                      key={item.canonicalModelKey}
                      data-testid="virtua-model-target-row"
                      data-model-key={item.canonicalModelKey}
                      htmlFor={controlName}
                      className="flex cursor-pointer items-start gap-2 rounded-sm px-1 py-1 text-sm hover:bg-muted/50"
                    >
                      <Checkbox
                        id={controlName}
                        aria-label={t("models.transfer.selectTarget", { name: item.displayName })}
                        checked={selectedTargetKeys.has(item.canonicalModelKey)}
                        onCheckedChange={(checked) => onToggleTarget(item.canonicalModelKey, checked === true)}
                      />
                      <span className="min-w-0">
                        <span className="block truncate font-medium">{item.displayName}</span>
                        <span className="block truncate text-xs text-muted-foreground">{item.canonicalModelKey}</span>
                      </span>
                    </label>
                  );
                }}
              </VList>
            )}
          </div>
        </div>
        <div className="space-y-2">
          <Label>{t("models.transfer.fieldsLabel")}</Label>
          <div className="grid gap-2 rounded-md border border-border p-3 sm:grid-cols-2">
            {MODEL_ANNOTATION_FIELDS.map((field) => {
              const fieldControl = `model-transfer-field-${field}`;
              return (
                <div key={field} className="flex items-center gap-2 text-sm">
                  <Checkbox
                    id={fieldControl}
                    checked={selectedFields.includes(field)}
                    onCheckedChange={(checked) => onFieldToggle(field, checked === true)}
                  />
                  <Label htmlFor={fieldControl} className="font-normal">
                    {t(`models.transfer.fields.${field}`)}
                  </Label>
                </div>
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
              <SelectItem value="merge">{t("models.transfer.conflictPolicies.merge")}</SelectItem>
              <SelectItem value="overwrite">{t("models.transfer.conflictPolicies.overwrite")}</SelectItem>
              <SelectItem value="skip">{t("models.transfer.conflictPolicies.skip")}</SelectItem>
            </SelectContent>
          </TypedSelect>
        </div>
        <Button
          type="button"
          onClick={onReview}
          disabled={!sourceKey || selectedTargetCount === 0 || selectedFields.length === 0}
          className="w-fit"
        >
          {t("models.transfer.review")}
        </Button>
      </div>
    </section>
  );
};
