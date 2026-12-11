import { type QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { ComposerDirtyProvider } from "@/hooks/useComposerDirty";
import { MobileNavigationProvider } from "@/hooks/useMobileNavigation";
import { MobileParametersProvider } from "@/hooks/useMobileParameters";
import { TempChatResetProvider } from "@/hooks/useTempChatReset";
import { TempChatSaveActionProvider } from "@/hooks/useTempChatSaveAction";
import { TestApplicationComposition } from "@/test/utils/applicationComposition";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { ChatPage } from "../chat";

const defaultModel = (): string | null => null;

// Mock translations
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// API error handler
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn(),
    handleSuccess: vi.fn(),
  }),
}));

export const mockModelsHook = {
  availableModels: [
    { id: "gpt-3.5-turbo", name: "GPT-3.5 Turbo" },
    { id: "gpt-4", name: "GPT-4" },
  ],
  selectedModel: "gpt-3.5-turbo",
  isLoadingModels: false,
  selectModel: vi.fn(),
  runningModels: new Set<string>(),
  refreshModels: vi.fn(),
};

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => mockModelsHook,
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({
    getModelState: vi.fn(() => ({
      isOn: false,
      isLocked: false,
      isLoading: false,
    })),
    toggleModelPower: vi.fn(),
    acquireModelLease: vi.fn(),
    releaseCurrentTabModelLease: vi.fn(),
    releaseAllModelLeases: vi.fn().mockResolvedValue("released"),
    syncWithRunningModels: vi.fn(),
  }),
}));

export const mockChatParams = {
  chatParams: { temperature: 0.7 },
  updateChatParam: vi.fn(),
  resetChatParams: vi.fn(),
  isDirty: false,
  workingPromptConfig: null,
};

vi.mock("@/features/chat/parameters/hooks/useChatParams", () => ({
  useChatParams: () => mockChatParams,
}));

const emptyChatUrlParams: Record<string, unknown> = {};

export const mockChatUrlParams = {
  params: emptyChatUrlParams,
  setChatParams: vi.fn(),
  mergeChatParams: vi.fn(),
  clearChatParams: vi.fn(),
};

vi.mock("@/features/chat/sessions/useChatUrlParams", () => ({
  useChatUrlParams: () => mockChatUrlParams,
}));

export const mockUserSetting = {
  setting: {
    ...USER_SETTING_DEFAULTS,
    settings: {
      ...USER_SETTING_DEFAULTS.settings,
      display: { timezone: "localtime" as const },
      chat: {
        ...USER_SETTING_DEFAULTS.settings.chat,
        auto_title_generation_enabled: true,
        auto_title_generation_prompt: "",
        auto_multiple_title_generation_prompt: "",
        auto_multiple_title_generation_max_tokens: 2000,
        title_generation_context_max_chars: 3000,
        chat_export_format: "json" as const,
      },
      model_runtime: { default_model: defaultModel() },
    },
    model_preferences: null,
  },
  syncSetting: vi.fn(),
  reloadSetting: vi.fn(),
  enqueueChatModelViewPatch: vi.fn(),
  isLoading: false,
};

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => mockUserSetting,
  useOptionalUserSetting: () => mockUserSetting,
}));

vi.mock("@/features/chat/import-export/useChatExport", () => ({
  useChatExport: () => ({
    exportFormat: "json",
    handleFormatChange: vi.fn(),
    includeMedia: false,
    handleIncludeMediaChange: vi.fn(),
    exportChat: vi.fn(),
  }),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn().mockResolvedValue(null),
  },
}));

type MockMessage = {
  id: string;
  role: string;
  parts: Array<{ type: string; text: string }>;
};

const createEmptyMessages = (): MockMessage[] => [];

export const mockUseChat = {
  messages: createEmptyMessages(),
  isLoading: false,
  streamingMessageId: null,
  sendMessage: vi.fn(),
  stopMessage: vi.fn(),
  clearChat: vi.fn(),
  loadMessages: vi.fn(),
  updateMessageId: vi.fn(),
  error: null,
  chatTree: { roots: [], nodeMap: new Map<string, unknown>() },
  activeMessageId: null,
  setActiveMessageId: vi.fn(),
  loadChatHistory: vi.fn(),
};

export const mockMessageListRender = vi.fn();

vi.mock("@/features/chat/hooks", () => ({
  useChatFacade: () => mockUseChat,
  useChatKeyboardShortcuts: vi.fn(),
}));

export const mockChatHistory: {
  data: unknown;
  isLoading: boolean;
  isFetching: boolean;
  error: unknown;
} = {
  data: null,
  isLoading: false,
  isFetching: false,
  error: null,
};

vi.mock("@/features/chat/sessions/useChatHistory", () => ({
  useChatHistory: () => mockChatHistory,
}));

vi.mock("@/features/chat/sessions/useSessionMutationAvailability", () => ({
  useSessionMutationAvailability: () => undefined,
}));

vi.mock("@/features/models/components/ModelAnnotationDialog", () => ({
  ModelAnnotationPopover: ({ children }: { children: ReactNode }) => (
    <div data-testid="model-annotation-popover">{children}</div>
  ),
}));

vi.mock("@/features/models/hooks/useModelCatalog", () => ({
  useModelCatalog: () => ({
    viewModel: {
      items: [],
      labelDefinitions: [],
      partialErrors: [],
      annotationMergeCandidates: [],
    },
    isLoading: false,
    error: null,
    refreshCatalog: vi.fn(),
  }),
}));

interface MessageListProps {
  capabilities: { canEditMessages: boolean };
  controllers: {
    itemCommands: {
      onCopyMessage: (content: string) => void;
    };
  };
  conversation?: {
    messages?: unknown[];
  };
}

vi.mock("@/features/chat/messages", () => ({
  MessageList: ({ capabilities, controllers, conversation }: MessageListProps) => {
    mockMessageListRender();
    return (
      <div data-testid="message-list">
        <span data-testid="message-count">{conversation?.messages?.length ?? 0}</span>
        <button type="button" onClick={() => controllers.itemCommands.onCopyMessage("test content")}>
          Copy Message
        </button>
        {capabilities.canEditMessages && <span data-testid="messages-editable" />}
      </div>
    );
  },
}));

interface ChatInputMockProps {
  inputValue: string;
  onInputChange: (value: string) => void;
  onSendMessage: () => void;
  isLoading: boolean;
}

vi.mock("@/features/chat/components/ChatInput", () => ({
  ChatInput: ({ inputValue, onInputChange, onSendMessage, isLoading }: ChatInputMockProps) => (
    <textarea
      data-testid="chat-input"
      value={inputValue}
      onChange={(e) => onInputChange(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          onSendMessage();
        }
      }}
      disabled={isLoading}
    />
  ),
}));

interface ChatActionsMockProps {
  send: {
    onSendMessage: () => void;
    onStopMessage: () => void;
    isLoading: boolean;
  };
}

vi.mock("@/features/chat/components/ChatActions", () => ({
  ChatActions: ({ send }: ChatActionsMockProps) => (
    <div data-testid="chat-actions">
      {send.isLoading ? (
        <button type="button" onClick={send.onStopMessage} data-testid="stop-button">
          Stop
        </button>
      ) : (
        <button type="button" onClick={send.onSendMessage} data-testid="send-button">
          Send
        </button>
      )}
    </div>
  ),
}));

interface ParametersPanelProps {
  onPinnedChange?: (pinned: boolean) => void;
  isPinned?: boolean;
  className?: string;
}

vi.mock("@/features/chat/parameters", () => ({
  ParametersPanel: ({ onPinnedChange, isPinned }: ParametersPanelProps) => (
    <div data-testid="parameters-panel">
      Parameters Panel Active
      {onPinnedChange && (
        <button type="button" onClick={() => onPinnedChange(!isPinned)} data-testid="toggle-parameters">
          {isPinned ? "Close" : "Open"}
        </button>
      )}
    </div>
  ),
}));

// Clipboard mock
export const mockWriteText = vi.fn(() => Promise.resolve());
Object.assign(navigator, {
  clipboard: {
    writeText: mockWriteText,
  },
});

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
  },
}));

export const setupMatchMediaMock = (matches = false) => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query) => ({
      matches,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
};

export const createTree = (queryClient: QueryClient, initialEntries?: string[]) => (
  <QueryClientProvider client={queryClient}>
    <MobileNavigationProvider>
      <MobileParametersProvider>
        <ComposerDirtyProvider>
          <TempChatSaveActionProvider>
            <TempChatResetProvider>
              <MemoryRouter initialEntries={initialEntries ?? [ROUTES.CHAT]}>
                <TestApplicationComposition>
                  <Routes>
                    <Route path={ROUTES.CHAT} element={<ChatPage />} />
                    <Route path={`${ROUTES.CHAT}/:id`} element={<ChatPage />} />
                  </Routes>
                </TestApplicationComposition>
              </MemoryRouter>
            </TempChatResetProvider>
          </TempChatSaveActionProvider>
        </ComposerDirtyProvider>
      </MobileParametersProvider>
    </MobileNavigationProvider>
  </QueryClientProvider>
);

export const resetMocks = () => {
  vi.clearAllMocks();
  mockUseChat.sendMessage.mockImplementation(async (_message, _role, options) => {
    options?.onAdmitted?.();
    return { admission: "admitted", status: "noop" };
  });
  mockWriteText.mockClear();
  mockMessageListRender.mockClear();
  mockUseChat.isLoading = false;
  mockUseChat.messages = createEmptyMessages();
  mockUseChat.error = null;
  mockUseChat.chatTree = { roots: [], nodeMap: new Map() };
  mockUseChat.activeMessageId = null;
  mockChatHistory.data = null;
  mockChatHistory.isLoading = false;
  mockChatHistory.isFetching = false;
  mockChatHistory.error = null;
  mockModelsHook.availableModels = [
    { id: "gpt-3.5-turbo", name: "GPT-3.5 Turbo" },
    { id: "gpt-4", name: "GPT-4" },
  ];
  mockModelsHook.selectedModel = "gpt-3.5-turbo";
  mockModelsHook.isLoadingModels = false;
  mockModelsHook.selectModel = vi.fn();
  mockChatUrlParams.params = {};
  mockChatUrlParams.setChatParams = vi.fn();
  mockChatUrlParams.mergeChatParams = vi.fn();
  mockChatUrlParams.clearChatParams = vi.fn();
  mockUserSetting.setting.settings.model_runtime.default_model = null;
  setupMatchMediaMock(false);
};
