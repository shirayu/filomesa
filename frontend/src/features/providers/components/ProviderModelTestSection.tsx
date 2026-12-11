import { InlineNotice } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import type { LlamaSwapCompatibility, ProviderDraftModel } from "@/types/api/types.gen";
import { LlamaSwapCompatibilityNotice } from "./LlamaSwapCompatibilityNotice";

// Compatibility is judged by the backend and shown independently of the model-list outcome.
interface ModelTestCompatibility {
  compatibility: LlamaSwapCompatibility | null;
}

export type ModelTestState =
  | { status: "idle" }
  | { status: "loading" }
  | ({ status: "success"; models: ProviderDraftModel[] } & ModelTestCompatibility)
  | ({ status: "empty" } & ModelTestCompatibility)
  | ({ status: "partial"; models: ProviderDraftModel[]; warningCount: number } & ModelTestCompatibility)
  | ({ status: "error"; message: string } & ModelTestCompatibility);

const needsRetry = (state: ModelTestState): boolean =>
  state.status === "error" ||
  (state.status !== "idle" && state.status !== "loading" && state.compatibility?.eligibility === "unknown");

interface ProviderConnectionCheckSectionProps {
  modelTestState: ModelTestState;
  onTestModels: () => Promise<void>;
  disabled?: boolean;
  labels: {
    running: string;
    testModels: string;
    retry: string;
    resultCount: (count: number) => string;
    empty: string;
    partial: (count: number, warningCount: number) => string;
  };
}

export const ProviderConnectionCheckSection = ({
  modelTestState,
  onTestModels,
  disabled = false,
  labels,
}: ProviderConnectionCheckSectionProps) => (
  <div className="space-y-2">
    <div className="flex items-center gap-2">
      <Button
        type="button"
        variant="outline"
        onClick={onTestModels}
        disabled={disabled || modelTestState.status === "loading"}
      >
        {modelTestState.status === "loading"
          ? labels.running
          : needsRetry(modelTestState)
            ? labels.retry
            : labels.testModels}
      </Button>
    </div>
    {modelTestState.status === "success" && (
      <InlineNotice variant="success" density="compact">
        {labels.resultCount(modelTestState.models.length)}
        <div className="mt-1 break-all">
          {modelTestState.models
            .slice(0, 5)
            .map((model) => model.id)
            .join(", ")}
        </div>
      </InlineNotice>
    )}
    {modelTestState.status === "empty" && (
      <InlineNotice variant="info" density="compact">
        {labels.empty}
      </InlineNotice>
    )}
    {modelTestState.status === "partial" && (
      <InlineNotice variant="warning" density="compact">
        {labels.partial(modelTestState.models.length, modelTestState.warningCount)}
        {modelTestState.models.length > 0 && (
          <div className="mt-1 break-all">
            {modelTestState.models
              .slice(0, 5)
              .map((model) => model.id)
              .join(", ")}
          </div>
        )}
      </InlineNotice>
    )}
    {modelTestState.status === "error" && (
      <InlineNotice variant="error" density="compact">
        {modelTestState.message}
      </InlineNotice>
    )}
    {modelTestState.status !== "idle" && modelTestState.status !== "loading" && modelTestState.compatibility && (
      <LlamaSwapCompatibilityNotice compatibility={modelTestState.compatibility} />
    )}
  </div>
);
