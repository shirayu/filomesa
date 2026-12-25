import { type ComponentType, useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { STORAGE_KEYS } from "@/constants/cache";
import { ROUTE_DISPLAY_META } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { useAuth } from "@/hooks/auth/useAuth";
import { ComposerDirtyProvider } from "@/hooks/useComposerDirty";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { MobileModelSelectProvider, useMobileModelSelect } from "@/hooks/useMobileModelSelect";
import { MobileNavigationProvider, useMobileNavigation } from "@/hooks/useMobileNavigation";
import { MobileParametersProvider, useMobileParameters } from "@/hooks/useMobileParameters";
import { MobileShellLabelProvider, useMobileShellLabelValue } from "@/hooks/useMobileShellLabel";
import { SettingsHeaderActionsProvider, useSettingsHeaderActions } from "@/hooks/useSettingsHeaderActions";
import { TempChatNavigationGuardProvider, useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { useTempChatReset } from "@/hooks/useTempChatReset";
import { TempChatSaveActionProvider, useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";
import { buildChatUrl } from "@/lib/chatUrl";
import { parseStoredBoolean } from "@/services/storage";
import type { NavigationInteraction } from "@/types/navigation";
import { GlobalMobileHeader } from "./GlobalMobileHeader";
import { VIEWPORT_LAYOUT } from "./layout-tokens";
import { buildSidebarNavigationItems, createNavigationItems } from "./navigation";
import { Sidebar } from "./Sidebar";
import { TempChatSaveButton } from "./TempChatSaveButton";

interface MainLayoutProps {
  children: React.ReactNode;
  composition?: ComponentType<{ children: React.ReactNode }>;
}

const getMobileShellLabel = (pathname: string, t: (key: string) => string) => {
  const routeMeta = Object.entries(ROUTE_DISPLAY_META).find(([route]) => route === pathname)?.[1];
  if (routeMeta) {
    return t(routeMeta.labelKey);
  }
  if (pathname === ROUTES.CHAT || pathname.startsWith(`${ROUTES.CHAT}/`)) {
    return t(ROUTE_DISPLAY_META[ROUTES.CHAT].labelKey);
  }
  return t("navigation.application");
};

const MainLayoutContent = ({ children }: MainLayoutProps) => {
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useLocalStorage<boolean>({
    key: STORAGE_KEYS.SIDEBAR_COLLAPSED,
    defaultValue: false,
    deserializer: parseStoredBoolean,
  });
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const isDesktopShellVisible = useMediaQuery(MEDIA_QUERIES.md);
  const isDesktopParametersVisible = useMediaQuery(MEDIA_QUERIES.lg);
  const navigate = useNavigate();
  const location = useLocation();
  const { t } = useTranslation();
  const { user } = useAuth();
  const { triggerReset } = useTempChatReset();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const { registerOpen } = useMobileNavigation();
  const { openParameters } = useMobileParameters();
  const { toggleModelSelect } = useMobileModelSelect();
  const { saveAction } = useTempChatSaveAction();
  const { settingsHeaderActions, invokeSave, invokeDiscard } = useSettingsHeaderActions();

  const handleSidebarPinnedChange = useCallback(
    (pinned: boolean) => {
      setIsSidebarCollapsed(!pinned);
    },
    [setIsSidebarCollapsed],
  );

  const isTempMode = useMemo(() => {
    const searchParams = new URLSearchParams(location.search);
    return searchParams.get("temp") === "true" && !location.pathname.includes(`${ROUTES.CHAT}/`);
  }, [location.search, location.pathname]);
  const currentSearchParams = useMemo(() => new URLSearchParams(location.search), [location.search]);
  const mobileShellLabelOverride = useMobileShellLabelValue();
  const mobileShellLabel = useMemo(
    () => mobileShellLabelOverride ?? getMobileShellLabel(location.pathname, t),
    [mobileShellLabelOverride, location.pathname, t],
  );

  const isChatWorkspacePage = useMemo(
    () =>
      location.pathname === ROUTES.CHAT ||
      (location.pathname.startsWith(`${ROUTES.CHAT}/`) && location.pathname !== ROUTES.CHAT_HISTORY),
    [location.pathname],
  );

  const handleNewChatClick = useCallback(
    (interaction: NavigationInteraction) => {
      interaction.preventDefault();
      confirmNavigation(() => {
        if (isTempMode && !saveAction.isVisible) {
          triggerReset();
        }
        void navigate(buildChatUrl());
      });
    },
    [confirmNavigation, isTempMode, navigate, saveAction.isVisible, triggerReset],
  );

  const handleTempChatClick = useCallback(
    (interaction: NavigationInteraction) => {
      interaction.preventDefault();
      if (isTempMode) {
        if (saveAction.isVisible) {
          confirmNavigation(() => undefined);
          return;
        }
        triggerReset();
      } else {
        void navigate(
          buildChatUrl({
            temp: true,
            model: currentSearchParams.get("model") ?? undefined,
            workflow: currentSearchParams.get("workflow") ?? undefined,
          }),
        );
      }
    },
    [confirmNavigation, currentSearchParams, isTempMode, navigate, saveAction.isVisible, triggerReset],
  );

  const navigationItems = useMemo(() => {
    const items = createNavigationItems(t, user?.role);
    return items.map((item) => {
      if (item.label === t("chat.actions.newChat")) {
        return {
          ...item,
          onClick: handleNewChatClick,
        };
      }
      if (item.label === t("chat.actions.newTempChat")) {
        return {
          ...item,
          onClick: handleTempChatClick,
          trailingAction: saveAction.isVisible ? <TempChatSaveButton /> : undefined,
        };
      }
      return item;
    });
  }, [t, user?.role, handleNewChatClick, handleTempChatClick, saveAction.isVisible]);

  const sidebarNavigationItems = useMemo(() => {
    return buildSidebarNavigationItems(
      navigationItems,
      {
        isChatWorkspacePage,
        isDesktopParametersVisible,
        isSidebarCollapsed: isSidebarCollapsed ?? false,
        currentChatHref: `${location.pathname}${location.search}`,
        onOpenWorkflows: () => {
          setIsDrawerOpen(false);
          openParameters("workflows");
        },
        onOpenExecution: () => {
          setIsDrawerOpen(false);
          openParameters("execution");
        },
        onOpenLog: () => {
          setIsDrawerOpen(false);
          openParameters("debug-log");
        },
        onOpenOutline: () => {
          setIsDrawerOpen(false);
          openParameters("outline");
        },
      },
      t,
    );
  }, [
    isChatWorkspacePage,
    isDesktopParametersVisible,
    isSidebarCollapsed,
    location.pathname,
    location.search,
    navigationItems,
    openParameters,
    t,
  ]);

  useEffect(() => {
    registerOpen(() => {
      setIsDrawerOpen(true);
    });
  }, [registerOpen]);

  return (
    <div className={`${VIEWPORT_LAYOUT.application} flex flex-col bg-background`}>
      {!isDesktopShellVisible ? (
        <GlobalMobileHeader
          label={mobileShellLabel}
          onToggleModelSelect={isChatWorkspacePage ? toggleModelSelect : undefined}
          onOpenParameters={isChatWorkspacePage ? () => openParameters("workflows") : undefined}
          settingsActions={
            settingsHeaderActions.isVisible
              ? {
                  isDirty: settingsHeaderActions.isDirty,
                  isSaving: settingsHeaderActions.isSaving,
                  hasErrors: settingsHeaderActions.hasErrors,
                  onSave: invokeSave,
                  onDiscard: invokeDiscard,
                }
              : undefined
          }
          icon={settingsHeaderActions.isVisible ? settingsHeaderActions.icon : undefined}
        />
      ) : null}

      <Sheet open={isDrawerOpen} onOpenChange={setIsDrawerOpen}>
        <SheetContent
          side="left"
          className="w-64 max-w-[calc(100vw-var(--safe-area-inset-left)-var(--safe-area-inset-right))] p-0"
          data-testid="mobile-navigation-sheet"
        >
          <Sidebar
            isPinned={true}
            onCollapse={() => setIsDrawerOpen(false)}
            forceVisible={true}
            navigationItems={sidebarNavigationItems}
            onNavigate={() => setIsDrawerOpen(false)}
          />
        </SheetContent>
      </Sheet>

      {/* Main Content */}
      <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
        {/* Page Content with Sidebar */}
        <div className="flex-1 flex overflow-hidden min-h-0">
          {/* Desktop Sidebar */}
          {isDesktopShellVisible ? (
            <Sidebar
              isPinned={!(isSidebarCollapsed ?? false)}
              onPinnedChange={handleSidebarPinnedChange}
              navigationItems={sidebarNavigationItems}
            />
          ) : null}

          {/* Content Area */}
          <div className="flex-1 min-h-0 overflow-hidden">{children}</div>
        </div>
      </main>
    </div>
  );
};

export const MainLayout = ({
  children,
  composition: Composition = ({ children: content }) => content,
}: MainLayoutProps) => {
  return (
    <MobileShellLabelProvider>
      <SettingsHeaderActionsProvider>
        <ComposerDirtyProvider>
          <TempChatSaveActionProvider>
            <TempChatNavigationGuardProvider>
              <MobileNavigationProvider>
                <MobileParametersProvider>
                  <MobileModelSelectProvider>
                    {/* biome-ignore lint/nursery/useReactCompiler: the component is injected once by application composition and keeps its identity */}
                    <Composition>
                      <MainLayoutContent>{children}</MainLayoutContent>
                    </Composition>
                  </MobileModelSelectProvider>
                </MobileParametersProvider>
              </MobileNavigationProvider>
            </TempChatNavigationGuardProvider>
          </TempChatSaveActionProvider>
        </ComposerDirtyProvider>
      </SettingsHeaderActionsProvider>
    </MobileShellLabelProvider>
  );
};
