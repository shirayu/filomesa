import { RefreshCw } from "lucide-react";
import { useTranslation } from "react-i18next";
import { InlineNotice, PageSection } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import type { VisualCategory } from "@/constants/visual-categories";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { useLlamaSwapConfig } from "@/hooks/api/useLlamaSwapConfig";
import { LlamaSwapReadbackSnapshot } from "./LlamaSwapReadbackSnapshot";

type ReadbackQuery = Pick<
  ReturnType<typeof useLlamaSwapConfig>,
  "data" | "error" | "isError" | "isFetching" | "isPending" | "refetch"
>;

interface LlamaSwapReadbackProps {
  category: VisualCategory;
  readback: ReadbackQuery;
}

export const LlamaSwapReadbackSection = ({ category, readback }: LlamaSwapReadbackProps) => {
  const { t } = useTranslation();
  const snapshot = readback.data;
  const unavailableLabel = t("providers.readback.unavailable");
  const authorizationError = readback.isError && normalizeApiError(readback.error).status === 403;
  const showLoading = readback.isPending && !snapshot;

  return (
    <PageSection
      header={{
        title: t("providers.readback.title"),
        category,
        actions: (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void readback.refetch()}
            disabled={readback.isFetching}
            aria-label={t("providers.llamaSwapGuide.refresh")}
            title={t("providers.llamaSwapGuide.refresh")}
          >
            <RefreshCw className={readback.isFetching ? "animate-spin" : undefined} aria-hidden="true" />
            <span className="sr-only sm:not-sr-only">{t("providers.llamaSwapGuide.refresh")}</span>
          </Button>
        ),
      }}
      contentClassName="space-y-4"
    >
      {showLoading && (
        <p className="text-muted-foreground text-sm" role="status">
          {t("providers.readback.loading")}
        </p>
      )}
      {authorizationError && (
        <InlineNotice variant="error" density="compact">
          {t("providers.readback.authorizedError")}
        </InlineNotice>
      )}
      {!showLoading && !authorizationError && (readback.isError || snapshot?.status === "unavailable") && (
        <InlineNotice variant="warning" density="compact">
          {t("providers.readback.upstreamUnavailable")}
        </InlineNotice>
      )}
      {!showLoading && snapshot && (
        <LlamaSwapReadbackSnapshot snapshot={snapshot} unavailableLabel={unavailableLabel} />
      )}
    </PageSection>
  );
};
