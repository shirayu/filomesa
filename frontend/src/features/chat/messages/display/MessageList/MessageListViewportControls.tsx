import { Locate, Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type ScrollControlProps = {
  isAutoScrollPaused: boolean;
  onPauseAutoScroll?: () => void;
  onResumeAutoScroll?: () => void;
  t: (key: string) => string;
};

export const ScrollAutoFollowButton = ({
  isAutoScrollPaused,
  onPauseAutoScroll,
  onResumeAutoScroll,
  t,
}: ScrollControlProps) => {
  const label = isAutoScrollPaused ? t("chat.generation.resumeAutoScroll") : t("chat.generation.pauseAutoScroll");

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      className={cn(
        "text-white hover:text-white",
        isAutoScrollPaused ? "bg-amber-500 hover:bg-amber-500" : "bg-emerald-500 hover:bg-emerald-500",
      )}
      onClick={isAutoScrollPaused ? onResumeAutoScroll : onPauseAutoScroll}
      title={label}
      aria-label={label}
    >
      {isAutoScrollPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
    </Button>
  );
};

export const EditingOffscreenIndicator = ({
  onScrollToEditor,
  t,
}: {
  onScrollToEditor: () => void;
  t: (key: string) => string;
}) => (
  <div
    className="pointer-events-auto flex items-center gap-1 rounded-md bg-background/95 p-1"
    data-inline-message-editor-interaction="retain"
  >
    <Button
      type="button"
      variant="secondary"
      size="sm"
      onClick={onScrollToEditor}
      className="gap-1.5"
      title={t("chat.edit.offscreenIndicator")}
      aria-label={t("chat.edit.offscreenIndicator")}
    >
      <Locate className="h-3.5 w-3.5" />
      {t("chat.edit.offscreenIndicator")}
    </Button>
  </div>
);
