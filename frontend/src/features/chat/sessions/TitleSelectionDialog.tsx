import { Check, Loader2, RefreshCw, Settings2, Square } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { ROUTES } from "@/constants/routes.gen";
import { cn } from "@/lib/utils";

interface TitleSelectionPopoverProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  titles: string[];
  onSelect: (title: string) => void;
  onRegenerate: () => void;
  availability?: {
    isRegenerating?: boolean;
    onStop?: () => void;
    persistedMutationUnavailableReason?: string;
  };
  children: React.ReactNode;
}

export const TitleSelectionPopover = ({
  open,
  onOpenChange,
  titles,
  onSelect,
  onRegenerate,
  availability = {},
  children,
}: TitleSelectionPopoverProps) => {
  const { t } = useTranslation();
  const [selectedTitle, setSelectedTitle] = useState<string | null>(null);
  const { isRegenerating = false, persistedMutationUnavailableReason, onStop } = availability;

  const handleSelect = (title: string) => {
    setSelectedTitle(title);
    onSelect(title);
    onOpenChange(false);
  };

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent className="w-96 p-3" align="start">
        <div className="space-y-1">
          <div className="flex items-center justify-between mb-2">
            <p className="text-sm font-medium">{t("chat.sessions.selectTitlePrompt")}</p>
            <div className="flex items-center gap-1">
              <SurfaceIconButton asChild size="icon-sm">
                <Link
                  to={ROUTES.SETTINGS_TITLE_GENERATION_ROOT}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={t("chat.sessions.titleGenerationSettings")}
                  title={t("chat.sessions.titleGenerationSettings")}
                  data-testid="title-generation-settings-link"
                >
                  <Settings2 className="h-4 w-4" />
                </Link>
              </SurfaceIconButton>
              {isRegenerating && onStop && (
                <SurfaceIconButton
                  size="icon-sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    onStop();
                  }}
                  title={t("chat.sessions.stopTitleGeneration")}
                  aria-label={t("chat.sessions.stopTitleGeneration")}
                >
                  <Square className="h-4 w-4" />
                </SurfaceIconButton>
              )}
              {titles.length > 0 && !isRegenerating && (
                <SurfaceIconButton
                  size="icon-sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRegenerate();
                  }}
                  disabled={Boolean(persistedMutationUnavailableReason)}
                  title={persistedMutationUnavailableReason ?? t("chat.sessions.regenerateTitles")}
                  aria-label={t("chat.sessions.regenerateTitles")}
                >
                  <RefreshCw className="h-4 w-4" />
                </SurfaceIconButton>
              )}
            </div>
          </div>
          {persistedMutationUnavailableReason ? (
            <p className="text-xs text-muted-foreground">{persistedMutationUnavailableReason}</p>
          ) : null}
          <div className="space-y-1 max-h-[300px] overflow-y-auto">
            {isRegenerating ? (
              <div className="flex items-center justify-center py-4">
                <Loader2 className="h-5 w-5 animate-spin mr-2" />
                <span className="text-sm text-muted-foreground">{t("chat.sessions.generatingTitles")}</span>
              </div>
            ) : (
              titles.map((title) => (
                <Button
                  key={title}
                  variant="ghost"
                  className={cn(
                    "w-full justify-start text-left h-auto py-2 px-3 hover:bg-accent whitespace-normal",
                    selectedTitle === title && "bg-accent",
                  )}
                  onClick={() => handleSelect(title)}
                  disabled={Boolean(persistedMutationUnavailableReason)}
                  title={persistedMutationUnavailableReason}
                >
                  <span className="flex-1 text-sm break-words">{title}</span>
                  {selectedTitle === title && <Check className="h-3 w-3 ml-2 flex-shrink-0" />}
                </Button>
              ))
            )}
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
};
