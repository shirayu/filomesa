import { AlertTriangle } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { PageContainer, type PageHeaderContent } from "@/components/layout/PageContainer";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { ROUTES } from "@/constants/routes.gen";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useOptionalSettingsHeaderActions } from "@/hooks/useSettingsHeaderActions";
import { useUnsavedSettingGuard } from "@/hooks/useUnsavedSettingGuard";
import { cn } from "@/lib/utils";
import { PAGE_LAYOUT } from "./layout-tokens";
import { SettingsFormActions } from "./settings-form-actions";

type BasePageTemplateProps = {
  children: ReactNode;
  header?: PageHeaderContent;
  actions?: ReactNode;
  backLink?: PageTemplateBackLink;
};

type PageTemplateBackLink = {
  to: string;
  label: ReactNode;
};

export const getAdminDashboardBackLink = (label: ReactNode): PageTemplateBackLink => ({
  to: ROUTES.ADMIN_ROOT,
  label,
});

export const getSettingsBackLink = (label: ReactNode): PageTemplateBackLink => ({
  to: ROUTES.SETTINGS_ROOT,
  label,
});

const pageWidth = {
  content: cn(PAGE_LAYOUT.base, PAGE_LAYOUT.widths.content),
  detail: cn(PAGE_LAYOUT.base, PAGE_LAYOUT.widths.detail),
  readable: cn(PAGE_LAYOUT.base, PAGE_LAYOUT.widths.readable),
} as const;

export function DashboardPageTemplate(props: BasePageTemplateProps) {
  return <PageContainer {...props} contentClassName={pageWidth.content} />;
}

export function ListPageTemplate(props: BasePageTemplateProps) {
  return <PageContainer {...props} contentClassName={pageWidth.content} />;
}

type DetailPageTemplateProps = BasePageTemplateProps & {
  variant?: "standard" | "bare";
};

export function DetailPageTemplate({ variant = "standard", ...props }: DetailPageTemplateProps) {
  if (variant === "bare") {
    return <>{props.children}</>;
  }

  return <PageContainer {...props} contentClassName={pageWidth.detail} />;
}

export function ReadablePageTemplate(props: BasePageTemplateProps) {
  return <PageContainer {...props} contentClassName={pageWidth.readable} />;
}

export type SettingsFormState = {
  isDirty?: boolean;
  isSaving?: boolean;
  hasErrors?: boolean;
  onSave?: () => void;
  onDiscard?: () => void;
};

export type SettingsFormPageTemplateProps = Omit<BasePageTemplateProps, "actions"> & {
  formState?: SettingsFormState;
  headerActions?: ReactNode;
};

export function SettingsFormPageTemplate({
  header,
  formState,
  headerActions,
  backLink,
  children,
}: SettingsFormPageTemplateProps) {
  const { t } = useTranslation();
  const { isDirty, isSaving, hasErrors = false, onSave, onDiscard } = formState ?? {};
  const canShowSettingActions = onSave && onDiscard && typeof isDirty === "boolean" && typeof isSaving === "boolean";
  const displayTitle = header?.title && isDirty ? `${header.title} (Unsaved)` : header?.title;
  const guard = useUnsavedSettingGuard({
    isDirty: Boolean(isDirty),
    onDiscard: onDiscard ?? (() => undefined),
  });
  const isMobileShellVisible = !useMediaQuery(MEDIA_QUERIES.md, { defaultValue: true });
  const settingsHeaderActionsContext = useOptionalSettingsHeaderActions();
  const setSettingsHeaderActions = settingsHeaderActionsContext?.setSettingsHeaderActions;
  const resetSettingsHeaderActions = settingsHeaderActionsContext?.resetSettingsHeaderActions;

  useEffect(() => {
    if (!canShowSettingActions) {
      resetSettingsHeaderActions?.();
      return;
    }

    setSettingsHeaderActions?.({
      isVisible: true,
      isDirty: Boolean(isDirty),
      isSaving: Boolean(isSaving),
      hasErrors,
      onSave,
      onDiscard: guard.requestDiscard,
      icon: header?.icon ? { Icon: header.icon, iconClassName: header.iconClassName } : undefined,
    });

    return () => {
      resetSettingsHeaderActions?.();
    };
  }, [
    canShowSettingActions,
    isDirty,
    isSaving,
    hasErrors,
    onSave,
    guard.requestDiscard,
    header?.icon,
    header?.iconClassName,
    setSettingsHeaderActions,
    resetSettingsHeaderActions,
  ]);

  const hideHeaderForMobileShell = isMobileShellVisible && canShowSettingActions;

  return (
    <PageContainer
      contentClassName={pageWidth.content}
      backLink={backLink}
      header={
        hideHeaderForMobileShell ? { ...header, title: undefined, icon: undefined } : { ...header, title: displayTitle }
      }
      actions={
        headerActions || (canShowSettingActions && !hideHeaderForMobileShell) ? (
          <>
            {headerActions}
            {canShowSettingActions && !hideHeaderForMobileShell ? (
              <SettingsFormActions
                isDirty={isDirty}
                isSaving={isSaving}
                hasErrors={hasErrors}
                onSave={onSave}
                onDiscard={guard.requestDiscard}
              />
            ) : null}
          </>
        ) : null
      }
    >
      {children}
      {canShowSettingActions ? (
        <IntentAlertDialog
          state={{
            open: guard.discardDialogOpen,
            onOpenChange: (open) => {
              if (!open) guard.cancelDiscard();
            },
          }}
          content={{
            intent: "warning",
            icon: AlertTriangle,
            title: t("userSettings.dirty.title"),
            description: t("userSettings.dirty.description"),
            cancelLabel: t("userSettings.dirty.keepEditing"),
          }}
          actions={{
            primary: {
              label: t("userSettings.dirty.discard"),
              variant: "destructive",
              onClick: guard.confirmDiscard,
            },
          }}
        />
      ) : null}
    </PageContainer>
  );
}

type TabbedPageTemplateTab = {
  to: string;
  label: ReactNode;
  active: boolean;
  badge?: ReactNode;
};

type TabbedPageTemplateProps = BasePageTemplateProps & {
  tabsLabel: string;
  tabs: readonly TabbedPageTemplateTab[];
};

const tabLinkClassName =
  "inline-flex min-h-8 shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-sm px-3 py-1.5 text-sm font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2";

const tabLinkStateClassName = (active: boolean) =>
  active ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground";

export function TabbedPageTemplate({ tabsLabel, tabs, children, ...pageProps }: TabbedPageTemplateProps) {
  const activeTabRef = useRef<HTMLAnchorElement>(null);
  const activeTabPath = tabs.find((tab) => tab.active)?.to;

  useEffect(() => {
    if (!activeTabPath) return;
    activeTabRef.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeTabPath]);

  const tabList = (
    <div
      aria-label={tabsLabel}
      role="tablist"
      aria-orientation="horizontal"
      className="flex w-full min-w-0 max-w-full flex-nowrap items-center justify-start gap-1 overflow-x-auto overscroll-x-contain rounded-md bg-muted p-1"
    >
      {tabs.map((tab) => (
        <Link
          key={tab.to}
          to={tab.to}
          role="tab"
          aria-selected={tab.active}
          ref={tab.active ? activeTabRef : undefined}
          className={cn(tabLinkClassName, tabLinkStateClassName(tab.active))}
        >
          {tab.label}
          {tab.badge}
        </Link>
      ))}
    </div>
  );

  return (
    <PageContainer {...pageProps} contentClassName={pageWidth.content} headerContentAfter={tabList}>
      {children}
    </PageContainer>
  );
}

type PageTemplateSectionProps = {
  children: ReactNode;
  className?: string;
};

export function PageTemplateSection({ children, className }: PageTemplateSectionProps) {
  return <section className={cn(PAGE_LAYOUT.section, className)}>{children}</section>;
}
