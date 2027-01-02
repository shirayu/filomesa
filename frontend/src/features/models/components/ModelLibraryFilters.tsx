import { Search } from "lucide-react";
import { useTranslation } from "react-i18next";
import { ModelLabelInlineContent } from "@/components/ModelLabelDisplay";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import { parseModelLabelId } from "@/types/semantic-types.gen";
import type { ModelLibraryFilters as ModelLibraryFilterState } from "../hooks/useModelLibraryView";
import { MODEL_LIBRARY_ANNOTATION_FILTERS, MODEL_LIBRARY_SORT_KEYS } from "../hooks/useModelLibraryView";

type ModelLibraryFiltersProps = {
  filters: ModelLibraryFilterState;
  providerOptions: string[];
  labels: ModelLabelDefinition[];
  onFiltersChange: (filters: ModelLibraryFilterState) => void;
};

export const ModelLibraryFilters = ({
  filters,
  providerOptions,
  labels,
  onFiltersChange,
}: ModelLibraryFiltersProps) => {
  const { t } = useTranslation();
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const labelSelectValue: string = filters.labelId;

  return (
    <>
      <div className="space-y-2">
        <Label htmlFor="model-library-search">{t("models.library.filters.search")}</Label>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <ClearableSearchInput
            id="model-library-search"
            className="pl-9"
            value={filters.query}
            onValueChange={(query) => onFiltersChange({ ...filters, query })}
            placeholder={t("models.library.filters.searchPlaceholder")}
          />
        </div>
      </div>
      <div className="space-y-2">
        <Label>{t("models.library.filters.label")}</Label>
        <Select
          value={labelSelectValue}
          onValueChange={(value) =>
            onFiltersChange({
              ...filters,
              labelId: value === "all" ? "all" : parseModelLabelId(value),
            })
          }
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("models.library.filters.allLabels")}</SelectItem>
            {labels.map((label) => {
              // lint: closed-contract-boundary-exempt - Radix SelectItem value prop is a third-party string-typed API
              const optionValue: string = label.label_id;
              return (
                <SelectItem key={label.label_id} value={optionValue}>
                  <span className="inline-flex items-center gap-1">
                    <ModelLabelInlineContent label={label} />
                  </span>
                </SelectItem>
              );
            })}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label>{t("models.library.filters.provider")}</Label>
        <Select value={filters.provider} onValueChange={(value) => onFiltersChange({ ...filters, provider: value })}>
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("models.library.filters.allProviders")}</SelectItem>
            {providerOptions.map((provider) => (
              <SelectItem key={provider} value={provider}>
                {provider}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="space-y-2">
        <Label>{t("models.library.filters.sort")}</Label>
        <TypedSelect
          allowedValues={MODEL_LIBRARY_SORT_KEYS}
          value={filters.sort}
          onValueChange={(sort) => onFiltersChange({ ...filters, sort })}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="name">{t("models.library.sort.name")}</SelectItem>
            <SelectItem value="provider">{t("models.library.sort.provider")}</SelectItem>
            <SelectItem value="favorite">{t("models.library.sort.favorite")}</SelectItem>
            <SelectItem value="size">{t("models.library.sort.size")}</SelectItem>
            <SelectItem value="context">{t("models.library.sort.context")}</SelectItem>
            <SelectItem value="capabilities">{t("models.library.sort.capabilities")}</SelectItem>
            <SelectItem value="family">{t("models.library.sort.family")}</SelectItem>
          </SelectContent>
        </TypedSelect>
      </div>
      <div className="space-y-2 lg:col-start-4">
        <Label>{t("models.library.filters.annotation")}</Label>
        <TypedSelect
          allowedValues={MODEL_LIBRARY_ANNOTATION_FILTERS}
          value={filters.annotation}
          onValueChange={(annotation) => onFiltersChange({ ...filters, annotation })}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("models.library.filters.allAnnotations")}</SelectItem>
            <SelectItem value="annotated">{t("models.library.filters.annotated")}</SelectItem>
            <SelectItem value="unannotated">{t("models.library.filters.unannotated")}</SelectItem>
          </SelectContent>
        </TypedSelect>
      </div>
    </>
  );
};
