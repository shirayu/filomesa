import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

/**
 * Auxiliary, non-canonical hint that another tab is generating in the visible session. The state
 * behind it is lossy and tab-local; the badge never gates mutations or proves canonical state.
 */
export const CrossTabGenerationHintBadge = () => {
  const { t } = useTranslation();

  return (
    <div
      data-testid="cross-tab-generation-hint"
      role="status"
      className="flex items-center gap-2 rounded-md bg-background/95 px-3 py-2 text-sm shadow-md backdrop-blur"
    >
      <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
      <span className="text-muted-foreground">{t("chat.generation.remoteHint")}</span>
    </div>
  );
};
