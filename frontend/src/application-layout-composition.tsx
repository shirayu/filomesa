import { lazy, type MouseEvent, type ReactNode, Suspense } from "react";
import { Link, useNavigate } from "react-router";
import { ApplicationSidebarSlotsProvider } from "@/components/layout/application-sidebar-slots";
import { ModelAnnotationPopoverProvider } from "@/components/ModelAnnotationPopover";
import { ModelLibraryLinkProvider, ModelSelectorPortProvider } from "@/components/model-selector";
import { ROUTES } from "@/constants/routes.gen";
import { ModelSelect as ChatModelSelect } from "@/features/chat/components/layout/ModelSelect";
import { useModelSelectorState as useChatModelSelectorState } from "@/features/chat/components/layout/useModelSelectorState";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { searchAllChatMessages } from "@/features/chat/sessions/chatMessageSearchService";
import {
  SessionDepartureProvider,
  useOptionalSessionDepartureManager,
} from "@/features/chat/sessions/sessionDepartureManager";
import { GlobalSearchProvider } from "@/features/global-search/GlobalSearchProvider";
import { ModelAnnotationPopover as ModelAnnotationPopoverImplementation } from "@/features/models/components/ModelAnnotationDialog";
import { NotificationBell } from "@/features/notifications/NotificationBell";
import { useAuth } from "@/hooks/auth/useAuth";
import { useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { UserSettingProvider } from "@/hooks/useUserSetting";
import type { GlobalChatSearchPort } from "@/types/globalChatSearch";

// Keep the session list in a separate chunk, as it was before the slot move; a static import
// changed sidebar load timing enough to break the multi-tab auth refresh race under CPU throttling.
const ChatSessionList = lazy(() =>
  import("@/features/chat/sessions/ChatSessionList").then((module) => ({ default: module.ChatSessionList })),
);

const ChatSessionQuickActions = lazy(() =>
  import("@/features/chat/sessions/ChatSessionQuickActions").then((module) => ({
    default: module.ChatSessionQuickActions,
  })),
);

const globalChatSearchPort: GlobalChatSearchPort = {
  searchMessages: (terms, offset, limit) => searchAllChatMessages(terms, undefined, offset, limit),
  reconcileSession: (queryClient, sessionId) => triggerChatHistoryReconciliation(queryClient, sessionId, "route"),
};

const ModelLibraryRouteLink = ({ onNavigate, label }: { onNavigate: () => void; label: string }) => {
  const navigate = useNavigate();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const handleOpenModelLibrary = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    confirmNavigation(() => {
      onNavigate();
      void navigate(ROUTES.MODELS_ROOT);
    });
  };

  return (
    <Link
      to={ROUTES.MODELS_ROOT}
      onClick={handleOpenModelLibrary}
      className="block rounded-sm px-2 py-1.5 text-sm text-muted-foreground hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {label}
    </Link>
  );
};

// Authenticated and admin routes are already wrapped by ProtectedRoute/AdminRoute, which own
// UserSettingProvider and the auth gate, so the user-scoped sidebar slots are always safe there.
export const ApplicationLayoutComposition = ({ children }: { children: ReactNode }) => (
  <SessionDepartureProvider>
    <ApplicationLayoutCompositionContent userScopedSidebar>{children}</ApplicationLayoutCompositionContent>
  </SessionDepartureProvider>
);

// Public main-shell routes have no auth gate and no UserSettingProvider. User-scoped sidebar slots
// (session list, quick actions) are offered only to a signed-in visitor, inside their own provider;
// a signed-out or not-yet-resolved visitor gets the shell without them.
export const PublicApplicationLayoutComposition = ({ children }: { children: ReactNode }) => {
  const { isAuthenticated, isLoading } = useAuth();
  if (isAuthenticated && !isLoading) {
    return (
      <UserSettingProvider>
        <ApplicationLayoutComposition>{children}</ApplicationLayoutComposition>
      </UserSettingProvider>
    );
  }
  return (
    <SessionDepartureProvider>
      <ApplicationLayoutCompositionContent userScopedSidebar={false}>{children}</ApplicationLayoutCompositionContent>
    </SessionDepartureProvider>
  );
};

const ApplicationLayoutCompositionContent = ({
  children,
  userScopedSidebar,
}: {
  children: ReactNode;
  userScopedSidebar: boolean;
}) => {
  const departureCommand = useOptionalSessionDepartureManager()?.command;
  const renderModelLibraryLink = (onNavigate: () => void, label: string) => (
    <ModelLibraryRouteLink onNavigate={onNavigate} label={label} />
  );
  return (
    <ModelAnnotationPopoverProvider component={ModelAnnotationPopoverImplementation}>
      <ApplicationSidebarSlotsProvider
        value={{
          notificationBell: <NotificationBell />,
          departureCommand,
          renderSessionList: userScopedSidebar
            ? (props) => (
                <Suspense fallback={<p className="px-3 py-2 text-xs text-muted-foreground">Loading sessions...</p>}>
                  <ChatSessionList {...props} />
                </Suspense>
              )
            : undefined,
          renderQuickActions: userScopedSidebar
            ? (props) => (
                <Suspense fallback={<p className="px-3 py-2 text-xs text-muted-foreground">Loading sessions...</p>}>
                  <ChatSessionQuickActions {...props} />
                </Suspense>
              )
            : undefined,
        }}
      >
        <ModelLibraryLinkProvider value={renderModelLibraryLink}>
          <ModelSelectorPortProvider
            // biome-ignore lint/nursery/useReactCompiler: hooks are injected through the composition port and stay the same for its lifetime
            value={{ ModelSelect: ChatModelSelect, useModelSelectorState: useChatModelSelectorState }}
          >
            <GlobalSearchProvider chatSearchPort={globalChatSearchPort}>{children}</GlobalSearchProvider>
          </ModelSelectorPortProvider>
        </ModelLibraryLinkProvider>
      </ApplicationSidebarSlotsProvider>
    </ModelAnnotationPopoverProvider>
  );
};
