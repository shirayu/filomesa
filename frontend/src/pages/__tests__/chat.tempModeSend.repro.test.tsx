import { render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useChatPageFacade } from "@/features/chat/facade/useChatPageFacade";
import { MobileNavigationProvider } from "@/hooks/useMobileNavigation";
import { MobileParametersProvider } from "@/hooks/useMobileParameters";
import { TempChatResetProvider } from "@/hooks/useTempChatReset";
import { TempChatSaveActionProvider, useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

interface MinimalChatState {
  meta: {
    isLoadingHistory: boolean;
    historyData: { session?: { title?: string } } | null;
  };
  ui: {
    isBranchNavigatorVisible: boolean;
    setIsBranchNavigatorVisible: (value: boolean) => void;
  };
  chat: {
    actions: {
      clearChat: () => void;
    };
    data: {
      allMessages: Array<{ id: string }>;
      messages: Array<{ id: string }>;
      isLoading: boolean;
    };
  };
  models: {
    selectedModel: string | null;
  };
  session: {
    isSavingTempChat: boolean;
    isTempMode: boolean;
    sessionId?: string;
    saveTempChat: () => Promise<void>;
    setTempChatTitle: (title: string | null) => void;
    tempChatTitle: string | null;
  };
  params: {
    workflowManager: {
      workflows: unknown[];
    };
    workflowInteractions: unknown[];
    applyUiActionInteractions: (workflowId: string, interactions: unknown[]) => void;
    appendActivityLog: () => void;
    onNotification: () => void;
    fillComposerTextRef: { current: null };
  };
}

const saveTempChatMock = vi.fn(async () => undefined);

const createMockState = (): MinimalChatState => ({
  meta: {
    isLoadingHistory: false,
    historyData: null,
  },
  ui: {
    isBranchNavigatorVisible: false,
    setIsBranchNavigatorVisible: vi.fn(),
  },
  chat: {
    actions: {
      clearChat: vi.fn(),
    },
    data: {
      allMessages: [],
      messages: [],
      isLoading: false,
    },
  },
  models: {
    selectedModel: null,
  },
  session: {
    isSavingTempChat: false,
    isTempMode: true,
    sessionId: undefined,
    saveTempChat: saveTempChatMock,
    setTempChatTitle: vi.fn(),
    tempChatTitle: null,
  },
  params: {
    workflowManager: {
      workflows: [],
    },
    workflowInteractions: [],
    applyUiActionInteractions: vi.fn(),
    appendActivityLog: vi.fn(),
    onNotification: vi.fn(),
    fillComposerTextRef: { current: null },
  },
});

let mockState: MinimalChatState = createMockState();

vi.mock("@/features/chat/facade/useChatPageState", () => ({
  useChatPageState: () => mockState,
}));

vi.mock("@/features/chat/facade/useChatPageHandlers", () => ({
  useChatPageHandlers: () => ({
    hasBranchNavigatorContent: () => true,
  }),
}));

vi.mock("@/features/chat/facade/useChatPageModelChoice", () => ({
  useChatPageModelChoice: () => ({}),
}));

vi.mock("@/features/chat/facade/useChatPageProps", () => ({
  useChatPageProps: () => ({
    headerProps: {},
    branchNavigatorProps: null,
    messageListProps: {},
    composerProps: {},
    sidebarProps: {},
    floatingElements: null,
  }),
}));

const FacadeProbe = () => {
  useChatPageFacade();
  const { saveAction } = useTempChatSaveAction();

  if (!saveAction.isVisible) {
    return <div data-testid="save-action-hidden" />;
  }

  return <button type="button" data-testid="save-action-visible" disabled={saveAction.isDisabled} />;
};

const wrapper = ({ children }: { children: ReactNode }) => (
  <MobileNavigationProvider>
    <MobileParametersProvider>
      <TempChatSaveActionProvider>
        <TempChatResetProvider>{children}</TempChatResetProvider>
      </TempChatSaveActionProvider>
    </MobileParametersProvider>
  </MobileNavigationProvider>
);

let consoleErrorSpy: ReturnType<typeof vi.spyOn>;

describe("ChatPage temp mode send repro", () => {
  beforeEach(() => {
    consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.clearAllMocks();
    mockState = createMockState();
  });

  it("shows save action after first temp chat send without maximum update depth errors", async () => {
    const { rerender } = render(<FacadeProbe />, { wrapper });

    expect(screen.getByTestId("save-action-hidden")).toBeInTheDocument();

    mockState.chat.data.allMessages = [{ id: "m1" }];
    rerender(<FacadeProbe />);

    expect(await screen.findByTestId("save-action-visible")).toBeInTheDocument();
    expect(screen.getByTestId("save-action-visible")).not.toBeDisabled();

    expect(consoleErrorSpy).not.toHaveBeenCalledWith(expect.stringContaining("Maximum update depth exceeded"));
  });
});
