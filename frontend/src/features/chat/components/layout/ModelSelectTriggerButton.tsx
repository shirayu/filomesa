import { PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import { ModelSelectFavoriteButton } from "./ModelSelectFavoriteButton";
import { ModelStatusGlyph, type ModelStatusState } from "./ModelStartupStatus";

const MODEL_SELECT_TRIGGER_CLASS =
  "w-full max-w-full min-w-0 md:min-w-[260px] h-10 items-center text-left overflow-hidden";
const MODEL_SELECT_VALUE_CLASS =
  "block w-0 min-w-0 flex-1 overflow-hidden text-ellipsis whitespace-nowrap text-left text-sm leading-snug";

export const ModelSelectTriggerButton = ({
  selectTriggerRef,
  openState,
  isDisabled,
  selectedModelPref,
  selectedModelObj,
  selectedStatusState,
  selectedModelDisplay,
  isLoadingModels,
  onToggleFavorite,
  t,
}: {
  selectTriggerRef: React.RefObject<HTMLButtonElement | null>;
  openState: boolean;
  isDisabled: boolean;
  selectedModelPref: ModelSetting | null | undefined;
  selectedModelObj: ModelResponse | undefined;
  selectedStatusState: ModelStatusState;
  selectedModelDisplay: string;
  isLoadingModels: boolean;
  onToggleFavorite?: (favorite: boolean) => Promise<void> | void;
  t: (key: string) => string;
}) => (
  <div className="relative w-full min-w-0">
    <PopoverTrigger asChild>
      <button
        ref={selectTriggerRef}
        type="button"
        className={cn(
          "flex h-10 w-full items-center justify-between rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
          MODEL_SELECT_TRIGGER_CLASS,
          selectedModelObj && "pl-10",
        )}
        data-testid="model-select-trigger"
        role="combobox"
        aria-autocomplete="none"
        aria-expanded={openState}
        disabled={isDisabled}
      >
        <div className="flex min-w-0 w-0 flex-1 items-center gap-2 overflow-hidden text-left whitespace-nowrap">
          {selectedModelObj?.supports_model_management && (
            <span className="shrink-0">
              <ModelStatusGlyph state={selectedStatusState} t={t} />
            </span>
          )}
          <span
            className={MODEL_SELECT_VALUE_CLASS}
            data-testid="model-select-value"
            data-placeholder={isLoadingModels ? t("chat.models.loading") : t("chat.models.select")}
          >
            {selectedModelDisplay || (isLoadingModels ? t("chat.models.loading") : t("chat.models.select"))}
          </span>
        </div>
      </button>
    </PopoverTrigger>
    {selectedModelObj ? (
      <div className="absolute left-1 top-1/2 -translate-y-1/2" data-testid="model-select-trigger-favorite-slot">
        <ModelSelectFavoriteButton
          isFavorite={selectedModelPref?.favorite === true}
          onToggleFavorite={isDisabled ? undefined : onToggleFavorite}
          t={t}
        />
      </div>
    ) : null}
  </div>
);
