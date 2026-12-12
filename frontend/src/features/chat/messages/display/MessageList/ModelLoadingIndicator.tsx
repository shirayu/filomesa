import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";

export const ModelLoadingIndicator = ({ event }: { event: ModelLoadingStreamEvent }) => {
  const { t } = useTranslation();
  return (
    <div className="absolute bottom-3 left-3 z-20 max-w-[calc(100%-1.5rem)]" data-testid="model-loading-status">
      <Badge variant="secondary" className="h-7 gap-1.5 px-2 text-xs font-medium">
        <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden />
        {t("chat.generation.modelLoading")}
        {typeof event.queue_position === "number" && (
          <span>
            {" "}
            {t("chat.generation.queuePosition")}: {event.queue_position}
          </span>
        )}
      </Badge>
    </div>
  );
};
