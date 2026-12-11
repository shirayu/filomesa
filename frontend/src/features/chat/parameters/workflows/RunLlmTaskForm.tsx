import { Variable } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { ModelCatalogStatus } from "@/features/chat/components/layout/ModelCatalogStatus";
import { ModelSelect } from "@/features/chat/components/layout/ModelSelect";
import { useModelSelectorState } from "@/features/chat/components/layout/useModelSelectorState";
import { useModels } from "@/hooks/resources/useModels";
import { useModelPreferences } from "@/hooks/useModelPreferences";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

const CURRENT_MODEL_TEMPLATE = "{{event.chat.selected_model}}";

// This picker has no notion of cross-tab model leases; it always renders unlocked.
const EMPTY_LOCKED_MODELS = new Set<WireModelId>();

// This picker always renders the select inline; it has no mobile collapse/expand panel.
const NOOP_SHOW_MOBILE_PANEL = () => {};

const serialize = (params: {
  model: string;
  promptTemplate: string;
  timeoutEnabled: boolean;
  timeoutInput: string;
  fallbackEnabled: boolean;
  fallback: string;
}): string => {
  const next: Record<string, unknown> = {};
  if (params.model) {
    next.model = params.model;
  }
  if (params.promptTemplate || Object.keys(next).length > 0) {
    next.prompt_template = params.promptTemplate;
  }
  if (params.timeoutEnabled) {
    const parsedTimeout = Number.parseInt(params.timeoutInput, 10);
    next.timeout_ms = Number.isFinite(parsedTimeout) && parsedTimeout > 0 ? parsedTimeout : 1;
  }
  if (params.fallbackEnabled && params.fallback) {
    next.fallback = params.fallback;
  }
  return Object.keys(next).length > 0 ? JSON.stringify(next, null, 2) : "";
};

export const RunLlmTaskForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const { availableModels, isLoadingModels, runningModels, availability, queryError, hasReceivedData, refreshModels } =
    useModels();
  const { getModelPreference } = useModelPreferences();
  const parsed = asObject(safeParse(paramsJson));
  const model = typeof parsed.model === "string" ? parsed.model : "";
  const promptTemplate = typeof parsed.prompt_template === "string" ? parsed.prompt_template : "";
  const timeoutEnabled = typeof parsed.timeout_ms === "number";
  const timeoutInput = typeof parsed.timeout_ms === "number" ? String(parsed.timeout_ms) : "";
  const fallbackEnabled = typeof parsed.fallback === "string";
  const fallback = parsed.fallback === "continue" ? "continue" : "stop_workflow";

  const serializeCurrent = (overrides: Partial<Parameters<typeof serialize>[0]>) =>
    serialize({
      model,
      promptTemplate,
      timeoutEnabled,
      timeoutInput,
      fallbackEnabled,
      fallback,
      ...overrides,
    });

  const sortedModels = useMemo(
    () =>
      [...availableModels].sort((a, b) => {
        const aLabel = a.name ? `${a.name} ${a.id}` : a.id;
        const bLabel = b.name ? `${b.name} ${b.id}` : b.id;
        return aLabel.localeCompare(bLabel);
      }),
    [availableModels],
  );
  const selectedModelForPicker: WireModelId | null = sortedModels.some((availableModel) => availableModel.id === model)
    ? trustedWireModelId(model)
    : null;
  const {
    isModelSelectOpen,
    modelFilter,
    setModelFilter,
    effectiveSettings,
    displayedModels,
    filteredModels,
    modelGroups,
    hasVisibleMatches,
    modelFilterInputRef,
    desktopSelectTriggerRef,
    collapsedGroups,
    handleToggleGroup,
    stopModelFilterKeyPropagation,
    handleModelValueChange,
    handleSelectOpenChange,
  } = useModelSelectorState({
    sortedModels,
    selectedModel: selectedModelForPicker,
    runningModels,
    getModelPreference,
    onSelectModel: (modelId) => onChange(serializeCurrent({ model: modelId })),
    mobileIntegration: { onShowMobilePanel: NOOP_SHOW_MOBILE_PANEL },
    t,
  });
  const modelFilterInput = (
    <ClearableSearchInput
      ref={modelFilterInputRef}
      value={modelFilter}
      onValueChange={setModelFilter}
      placeholder={t("chat.models.filterPlaceholder")}
      onKeyDownCapture={stopModelFilterKeyPropagation}
      onKeyUpCapture={stopModelFilterKeyPropagation}
      onKeyDown={stopModelFilterKeyPropagation}
      onPointerDown={(event) => event.stopPropagation()}
    />
  );

  return (
    <div className="space-y-2">
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">{t("chat.parameters.workflows.dialog.llmTaskModel")}</Label>
        <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
          <ModelSelect
            modelData={{
              selectedModel: selectedModelForPicker,
              sortedModels: displayedModels,
              visibleModels: filteredModels,
              modelStatus: { runningModels, lockedModels: EMPTY_LOCKED_MODELS },
              isLoadingModels,
              hasCatalogModels: sortedModels.length > 0,
            }}
            filterView={{
              modelFilter,
              modelFilterInput,
              hasVisibleMatches,
            }}
            groupingView={{
              modelGroups,
              groupingMode: effectiveSettings.groupingMode,
              collapsedGroups,
              onToggleGroup: handleToggleGroup,
            }}
            selectionControl={{
              selectTriggerRef: desktopSelectTriggerRef,
              openState: isModelSelectOpen,
              handleModelValueChange,
              handleSelectOpenChange,
              allowEmptySelection: true,
            }}
            annotations={{
              getModelPreference,
            }}
            contentClassName="max-h-[70vh] w-auto max-w-[calc(100vw-2rem)] md:min-w-[260px]"
            t={t}
          />
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-10 shrink-0 gap-1 px-3 text-xs"
            onClick={() => onChange(serializeCurrent({ model: CURRENT_MODEL_TEMPLATE }))}
          >
            <Variable className="h-3 w-3" />
            {t("chat.parameters.workflows.dialog.llmTaskUseCurrentModel")}
          </Button>
        </div>
        <ModelCatalogStatus
          hasReceivedData={hasReceivedData}
          hasModels={sortedModels.length > 0}
          queryError={queryError}
          availability={availability}
          onRefresh={refreshModels}
          t={t}
        />
        <Input
          className="h-7 text-xs"
          placeholder={t("chat.parameters.workflows.dialog.llmTaskModelPlaceholder")}
          value={model}
          onChange={(event) => onChange(serializeCurrent({ model: event.target.value }))}
        />
        <p className="text-xs text-muted-foreground/70">
          {t("chat.parameters.workflows.dialog.llmTaskModelDescription")}
        </p>
      </div>
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.llmTaskPromptTemplate")}
        </Label>
        <Textarea
          className="min-h-[96px] text-xs"
          placeholder={t("chat.parameters.workflows.dialog.llmTaskPromptTemplatePlaceholder")}
          value={promptTemplate}
          onChange={(event) => onChange(serializeCurrent({ promptTemplate: event.target.value }))}
        />
        <p className="text-xs text-muted-foreground/70">
          {t("chat.parameters.workflows.dialog.llmTaskPromptTemplateDescription")}
        </p>
      </div>
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-3">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.llmTaskTimeout")}
          </Label>
          <Switch
            checked={timeoutEnabled}
            onCheckedChange={(checked) => onChange(serializeCurrent({ timeoutEnabled: checked }))}
          />
        </div>
        {timeoutEnabled && (
          <Input
            type="number"
            min={1}
            step={1}
            className="h-7 text-xs"
            value={timeoutInput}
            onChange={(event) => onChange(serializeCurrent({ timeoutInput: event.target.value }))}
          />
        )}
      </div>
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-3">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.llmTaskFallback")}
          </Label>
          <Switch
            checked={fallbackEnabled}
            onCheckedChange={(checked) => onChange(serializeCurrent({ fallbackEnabled: checked }))}
          />
        </div>
        {fallbackEnabled && (
          <Select
            value={fallback}
            onValueChange={(nextFallback) => onChange(serializeCurrent({ fallback: nextFallback }))}
          >
            <SelectTrigger className="h-7 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="continue" className="text-xs">
                continue
              </SelectItem>
              <SelectItem value="stop_workflow" className="text-xs">
                stop_workflow
              </SelectItem>
            </SelectContent>
          </Select>
        )}
      </div>
    </div>
  );
};
