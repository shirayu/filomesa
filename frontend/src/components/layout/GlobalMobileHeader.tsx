import { Menu, PanelRightOpen, Save, SlidersHorizontal, Undo2 } from "lucide-react";
import type { ComponentType } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useMobileNavigation } from "@/hooks/useMobileNavigation";
import { cn } from "@/lib/utils";
import { VIEWPORT_LAYOUT } from "./layout-tokens";

export interface GlobalMobileHeaderSettingsActions {
  isDirty: boolean;
  isSaving: boolean;
  hasErrors: boolean;
  onSave: () => void;
  onDiscard: () => void;
}

export interface GlobalMobileHeaderIcon {
  Icon: ComponentType<{ className?: string }>;
  iconClassName?: string;
}

interface GlobalMobileHeaderProps {
  label: string;
  onToggleModelSelect?: () => void;
  onOpenParameters?: () => void;
  settingsActions?: GlobalMobileHeaderSettingsActions;
  icon?: GlobalMobileHeaderIcon;
}

export const GlobalMobileHeader = ({
  label,
  onToggleModelSelect,
  onOpenParameters,
  settingsActions,
  icon,
}: GlobalMobileHeaderProps) => {
  const { t } = useTranslation();
  const { openNavigation } = useMobileNavigation();

  return (
    <header className={VIEWPORT_LAYOUT.mobileHeader} data-testid="global-mobile-header">
      <Button
        variant="ghost"
        size="icon"
        className="touch-target shrink-0"
        onClick={openNavigation}
        aria-label={t("common.actions.openNavigation")}
        data-testid="mobile-navigation-trigger"
        title={t("common.actions.openNavigation")}
      >
        <Menu className="size-5" aria-hidden="true" />
      </Button>
      {icon ? <icon.Icon className={cn("size-5 shrink-0", icon.iconClassName)} aria-hidden="true" /> : null}
      <span className="min-w-0 flex-1 truncate text-sm font-semibold text-foreground">{label}</span>
      {settingsActions ? (
        <div className="flex min-w-0 shrink-0 items-center gap-1">
          {settingsActions.isDirty ? (
            <Badge className="shrink-0" variant="destructive">
              {t("userSettings.dirty.unsaved")}
            </Badge>
          ) : null}
          <Button
            type="button"
            variant="outline"
            size="icon"
            onClick={settingsActions.onDiscard}
            disabled={!settingsActions.isDirty || settingsActions.isSaving}
            aria-label={t("userSettings.dirty.discard")}
            title={t("userSettings.dirty.discard")}
          >
            <Undo2 className="size-4" aria-hidden="true" />
          </Button>
          <Button
            type="button"
            size="icon"
            onClick={settingsActions.onSave}
            disabled={!settingsActions.isDirty || settingsActions.isSaving || settingsActions.hasErrors}
            aria-label={t("common.actions.save")}
            title={t("common.actions.save")}
          >
            <Save className="size-4" aria-hidden="true" />
          </Button>
        </div>
      ) : null}
      {onToggleModelSelect ? (
        <Button
          variant="ghost"
          size="icon"
          className="touch-target shrink-0"
          onClick={onToggleModelSelect}
          aria-label={t("chat.models.toggleSelector")}
          data-testid="mobile-model-select-trigger"
          title={t("chat.models.toggleSelector")}
        >
          <SlidersHorizontal className="size-5" aria-hidden="true" />
        </Button>
      ) : null}
      {onOpenParameters ? (
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="touch-target shrink-0"
          onClick={onOpenParameters}
          aria-label={t("chat.parameters.title")}
          data-testid="mobile-parameters-open-trigger"
          title={t("chat.parameters.title")}
        >
          <PanelRightOpen className="size-5" aria-hidden="true" />
        </Button>
      ) : null}
    </header>
  );
};
