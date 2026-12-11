import { ChevronDown, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { DetailModalTemplate, ModalState } from "@/components/layout/modal-templates";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { OpenInNewTabLink } from "@/components/ui/open-in-new-tab-link";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ScrollArea } from "@/components/ui/scroll-area";
import { ROUTES } from "@/constants/routes.gen";
import { cn } from "@/lib/utils";
import {
  NOTIFICATION_LEVELS,
  NOTIFICATION_SOURCES,
  type NotificationLevel,
  type NotificationSource,
} from "@/types/notifications";
import { NotificationCenterItem } from "./NotificationCenterItem";
import { useNotificationCenter } from "./NotificationCenterProvider";
import { useNotificationActions, useNotificationHistory } from "./NotificationProvider";
import { NotificationTestPopover } from "./NotificationTestPopover";

const LEVELS = NOTIFICATION_LEVELS;
const SOURCES = NOTIFICATION_SOURCES;

type FilterOption<Value extends string> = {
  value: Value;
  label: string;
};

interface MultiSelectFilterProps<Value extends string> {
  label: string;
  allLabel: string;
  selected: readonly Value[];
  options: readonly FilterOption<Value>[];
  onToggle: (value: Value) => void;
  onClear: () => void;
}

const MultiSelectFilter = <Value extends string>({
  label,
  allLabel,
  selected,
  options,
  onToggle,
  onClear,
}: MultiSelectFilterProps<Value>) => {
  const { t } = useTranslation();
  const selectedLabel =
    selected.length === 0
      ? allLabel
      : selected.length === 1
        ? (options.find((option) => option.value === selected[0])?.label ?? allLabel)
        : t("notifications.center.filters.selectedCount", { count: selected.length });

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          hitArea="touch"
          aria-label={`${label}: ${selectedLabel}`}
          className="max-w-full gap-1.5 px-2.5"
        >
          <span className="truncate">
            {label}: {selectedLabel}
          </span>
          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-56 p-2">
        <div className="flex items-center justify-between gap-2 border-b border-border/60 px-2 pb-2">
          <span className="text-sm font-medium">{label}</span>
          {selected.length > 0 ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              hitArea="touch"
              className="h-8 px-2 text-xs"
              onClick={onClear}
            >
              {t("notifications.center.filters.clear")}
            </Button>
          ) : null}
        </div>
        <fieldset className="m-0 space-y-1 border-0 p-0 pt-1">
          <legend className="sr-only">{label}</legend>
          {options.map((option) => (
            <label
              key={option.value}
              htmlFor={`notification-filter-${option.value}`}
              className="flex min-h-11 cursor-pointer items-center gap-2 rounded-sm px-2 py-1 text-sm hover:bg-accent"
            >
              <Checkbox
                id={`notification-filter-${option.value}`}
                checked={selected.includes(option.value)}
                onCheckedChange={() => onToggle(option.value)}
                aria-label={option.label}
              />
              <span>{option.label}</span>
            </label>
          ))}
        </fieldset>
      </PopoverContent>
    </Popover>
  );
};

const toggleFilterValue = <Value extends string>(current: readonly Value[], value: Value): Value[] =>
  current.includes(value) ? current.filter((item) => item !== value) : [...current, value];

/**
 * Shared body for the Notifications modal and the fixed /notifications page; only the
 * wrapper (Dialog vs. page layout) differs, so this content is not duplicated between them.
 */
interface NotificationCenterContentProps {
  detailsMode?: "expand-on-click" | "always";
  scrollMode?: "modal" | "page";
}

export const NotificationCenterContent = ({
  detailsMode = "expand-on-click",
  scrollMode = "page",
}: NotificationCenterContentProps) => {
  const { t } = useTranslation();
  const history = useNotificationHistory();
  const { dismiss, clearAll, markRead } = useNotificationActions();
  const { expandedItemKey, setExpandedItemKey } = useNotificationCenter();
  const [levelFilters, setLevelFilters] = useState<NotificationLevel[]>([]);
  const [sourceFilters, setSourceFilters] = useState<NotificationSource[]>([]);
  const [isClearAllConfirmOpen, setIsClearAllConfirmOpen] = useState(false);

  const filteredHistory = useMemo(
    () =>
      history.filter(
        (item) =>
          (levelFilters.length === 0 || levelFilters.includes(item.level)) &&
          (sourceFilters.length === 0 || sourceFilters.includes(item.source)),
      ),
    [history, levelFilters, sourceFilters],
  );

  const handleToggle = (id: string) => {
    markRead(id);
    if (detailsMode === "always") {
      return;
    }
    setExpandedItemKey(expandedItemKey === id ? null : id);
  };

  const notificationList = (
    <div className={cn("divide-y divide-border/70", scrollMode === "modal" && "pr-3")} data-testid="notification-list">
      {filteredHistory.map((item) => (
        <NotificationCenterItem
          key={item.id}
          item={item}
          expanded={detailsMode === "always" || expandedItemKey === item.id}
          onToggle={handleToggle}
          onDismiss={dismiss}
        />
      ))}
    </div>
  );

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-end gap-2">
        <NotificationTestPopover />
        <Button
          type="button"
          size="icon-sm"
          variant="ghost"
          onClick={() => setIsClearAllConfirmOpen(true)}
          disabled={history.length === 0}
          aria-label={t("notifications.center.clearAll")}
          title={t("notifications.center.clearAll")}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>

      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <MultiSelectFilter
          label={t("notifications.center.filters.level")}
          allLabel={t("notifications.center.filters.allLevels")}
          selected={levelFilters}
          options={LEVELS.map((level) => ({
            value: level,
            label: t(`notifications.center.levels.${level}`),
          }))}
          onToggle={(level) => setLevelFilters((current) => toggleFilterValue(current, level))}
          onClear={() => setLevelFilters([])}
        />
        <MultiSelectFilter
          label={t("notifications.center.filters.source")}
          allLabel={t("notifications.center.filters.allSources")}
          selected={sourceFilters}
          options={SOURCES.map((source) => ({
            value: source,
            label: t(`notifications.center.sources.${source}`),
          }))}
          onToggle={(source) => setSourceFilters((current) => toggleFilterValue(current, source))}
          onClear={() => setSourceFilters([])}
        />
      </div>

      {filteredHistory.length === 0 ? (
        <ModalState variant="empty" density="compact" className="rounded-none border-0 px-0 py-6">
          {t("notifications.center.empty")}
        </ModalState>
      ) : scrollMode === "modal" ? (
        <ScrollArea className="max-h-[60vh]">{notificationList}</ScrollArea>
      ) : (
        notificationList
      )}

      <IntentAlertDialog
        state={{
          open: isClearAllConfirmOpen,
          onOpenChange: setIsClearAllConfirmOpen,
        }}
        content={{
          intent: "destructive",
          icon: Trash2,
          title: t("notifications.center.clearAllConfirmTitle"),
          description: t("notifications.center.clearAllConfirmMessage"),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: t("notifications.center.clearAll"),
            variant: "destructive",
            icon: Trash2,
            onClick: () => {
              clearAll();
              setIsClearAllConfirmOpen(false);
            },
          },
        }}
      />
    </div>
  );
};

export const NotificationCenter = () => {
  const { t } = useTranslation();
  const { isCenterOpen, setCenterOpen } = useNotificationCenter();

  return (
    <DetailModalTemplate
      open={isCenterOpen}
      onOpenChange={setCenterOpen}
      route={ROUTES.NOTIFICATIONS}
      title={t("notifications.center.title")}
      width="lg"
      headerActions={<OpenInNewTabLink to={ROUTES.NOTIFICATIONS} />}
    >
      {isCenterOpen && <NotificationCenterContent detailsMode="always" scrollMode="modal" />}
    </DetailModalTemplate>
  );
};
