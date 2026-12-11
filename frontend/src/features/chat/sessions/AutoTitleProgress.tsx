import { Loader2, Square } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

export const AutoTitleProgress = ({ onStop }: { onStop: () => void }) => {
  const { t } = useTranslation();
  return (
    <div className="flex shrink-0 items-center gap-1" role="status" data-testid="auto-title-generating">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      <span className="text-xs text-muted-foreground">{t("chat.sessions.generatingTitle")}</span>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={(e) => {
          e.stopPropagation();
          onStop();
        }}
        title={t("chat.sessions.stopTitleGeneration")}
        aria-label={t("chat.sessions.stopTitleGeneration")}
      >
        <Square className="h-4 w-4" />
      </Button>
    </div>
  );
};
