import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import React, { useEffect } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, vi } from "vitest";
import { useMobileParameters } from "@/hooks/useMobileParameters";
import { TempChatResetProvider, useTempChatReset } from "@/hooks/useTempChatReset";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import { useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";
import { createMockLocalStorage } from "@/test/mocks/localStorage";
import { TestApplicationComposition } from "@/test/utils/applicationComposition";
import type { NavigationInteraction } from "@/types/navigation";
import { parseSessionId } from "@/types/semantic-types.gen";
import { MainLayout } from "./MainLayout";

export const sidebarCalls: Array<{
  isPinned: boolean;
  onPinnedChange?: (pinned: boolean) => void;
  onCollapse?: () => void;
  forceVisible?: boolean;
  onNavigate?: () => void;
  navigationItems?: Array<{
    label: string;
    onClick?: (interaction: NavigationInteraction) => void;
    trailingAction?: React.ReactNode;
  }>;
}> = [];

export const { mockStorage, mockLocalStorage, clearMockStorage } = createMockLocalStorage();
vi.stubGlobal("localStorage", mockLocalStorage);
export const mockRegisteredResetHandler = vi.fn();
export const TEST_SESSION_ID = parseSessionId("00000000-0000-4000-8000-000000000201");

export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

export const setMatchMedia = (matchesDesktop: boolean) => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: matchesDesktop ? query === "(min-width: 768px)" || query === "(min-width: 1024px)" : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
};

export const setUnsupportedMatchMedia = (matchesDesktop: boolean) => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: matchesDesktop ? query === "(min-width: 768px)" || query === "(min-width: 1024px)" : false,
      media: query,
      onchange: null,
      dispatchEvent: vi.fn(),
    })),
  });
};

beforeEach(() => {
  sidebarCalls.length = 0;
  clearMockStorage();
  mockRegisteredResetHandler.mockReset();
  setMatchMedia(true);
});

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({ user: { username: "testuser", role: "user" } }),
  useOptionalAuth: () => ({ user: { username: "testuser", role: "user" } }),
}));

vi.mock("@/components/ui/sheet", () => ({
  Sheet: ({ children }: { children: React.ReactNode }) => <div data-testid="sheet">{children}</div>,
  SheetTrigger: ({ children, asChild }: { children: React.ReactNode; asChild?: boolean }) =>
    asChild ? children : <button type="button">{children}</button>,
  SheetContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const AlertDialogOpenContext = React.createContext(false);

vi.mock("@/components/ui/alert-dialog", () => ({
  AlertDialog: ({ open = false, children }: { open?: boolean; children: React.ReactNode }) => (
    <AlertDialogOpenContext.Provider value={open}>{children}</AlertDialogOpenContext.Provider>
  ),
  AlertDialogContent: ({ children }: { children: React.ReactNode }) => {
    const open = React.useContext(AlertDialogOpenContext);
    if (!open) {
      return null;
    }
    return <div>{children}</div>;
  },
  AlertDialogHeader: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  AlertDialogTitle: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  AlertDialogDescription: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  AlertDialogFooter: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  AlertDialogAction: ({ children, onClick }: { children: React.ReactNode; onClick?: () => void }) => (
    <button type="button" onClick={onClick}>
      {children}
    </button>
  ),
  AlertDialogCancel: ({ children }: { children: React.ReactNode }) => <button type="button">{children}</button>,
}));

vi.mock("./Sidebar", () => ({
  Sidebar: (props: {
    isPinned: boolean;
    onPinnedChange?: (pinned: boolean) => void;
    onCollapse?: () => void;
    onNavigate?: () => void;
    forceVisible?: boolean;
    navigationItems?: Array<{
      label: string;
      onClick?: (interaction: NavigationInteraction) => void;
      trailingAction?: React.ReactNode;
    }>;
  }) => {
    sidebarCalls.push(props);
    return (
      <div data-testid={`sidebar-${sidebarCalls.length}`} data-pinned={props.isPinned}>
        <button type="button" onClick={() => props.onPinnedChange?.(!props.isPinned)}>
          pin
        </button>
        {props.onCollapse && (
          <button type="button" onClick={props.onCollapse}>
            collapse
          </button>
        )}
        {props.onNavigate && (
          <button type="button" onClick={props.onNavigate}>
            navigate
          </button>
        )}
        {props.navigationItems?.map((item) => (
          <div key={item.label}>
            <button type="button" onClick={(event) => item.onClick?.(event)}>
              {item.label}
            </button>
            {item.trailingAction}
          </div>
        ))}
        {props.forceVisible && <span>mobile</span>}
      </div>
    );
  },
}));

const noopSave = async () => ({ status: "failed" as const });

export const SaveActionRegistrant = ({
  disabled = false,
  saving = false,
  onSave = noopSave,
}: {
  disabled?: boolean;
  saving?: boolean;
  onSave?: () => Promise<TempChatSaveResult>;
}) => {
  const { setSaveAction, resetSaveAction } = useTempChatSaveAction();
  const { registerResetHandler } = useTempChatReset();

  useEffect(() => {
    registerResetHandler(mockRegisteredResetHandler);
    // biome-ignore lint/nursery/useReactCompiler: test double that publishes a save action to the layout context like a real page
    setSaveAction({
      isVisible: true,
      isDisabled: disabled,
      isSaving: saving,
      onSave,
    });

    return () => {
      resetSaveAction();
    };
  }, [disabled, onSave, registerResetHandler, resetSaveAction, saving, setSaveAction]);

  return <div>page content</div>;
};

export const ResetRegistrant = () => {
  const { registerResetHandler } = useTempChatReset();

  useEffect(() => registerResetHandler(mockRegisteredResetHandler), [registerResetHandler]);

  return <div>page content</div>;
};

export const ParameterRegistrant = ({ onOpen }: { onOpen: (tab?: string) => void }) => {
  const { registerToggle } = useMobileParameters();
  useEffect(() => {
    registerToggle(onOpen);
  }, [onOpen, registerToggle]);
  return <div>page content</div>;
};

export const LocationProbe = () => {
  const location = useLocation();
  return <div data-testid="location-probe">{`${location.pathname}${location.search}`}</div>;
};

export const getNavigationItem = (label: string) =>
  sidebarCalls.at(-1)?.navigationItems?.find((item) => item.label === label);

export const getDesktopSidebarCalls = () => sidebarCalls.filter((call) => !call.forceVisible);

export const getLatestDesktopSidebarCall = () => getDesktopSidebarCalls().at(-1);

export const getLatestMobileSidebarCall = () => sidebarCalls.filter((call) => call.forceVisible).at(-1);

export const renderMainLayout = ({
  initialEntries = ["/"],
  children = <div>page content</div>,
}: {
  initialEntries?: string[];
  children?: React.ReactNode;
} = {}) => {
  const queryClient = createQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <TempChatResetProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <TestApplicationComposition>
            <MainLayout>{children}</MainLayout>
          </TestApplicationComposition>
        </MemoryRouter>
      </TempChatResetProvider>
    </QueryClientProvider>,
  );
};
