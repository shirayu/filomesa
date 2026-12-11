/**
 * Tests for ChatComposer dirty state and discardComposerDraft (J2, J5).
 * Uses real ComposerDirtyProvider and TempChatResetProvider so handlers
 * are registered through the real mechanism.
 */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { forwardRef, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import { ComposerDirtyProvider, useComposerDirty } from "@/hooks/useComposerDirty";
import { TempChatNavigationGuardProvider, useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { TempChatResetProvider, useTempChatReset } from "@/hooks/useTempChatReset";
import { TempChatSaveActionProvider } from "@/hooks/useTempChatSaveAction";
import type { ChatExportFormat } from "@/types/api/types.gen";
import { TestChatComposer as ChatComposer } from "./fixtures/TestChatComposer";

// --- stable mocks ---

const mockDiscardAll = vi.fn();
let currentAttachedImages: { id: string }[] = [];

vi.mock("@/features/chat/hooks/useComposerAttachments", () => ({
  useComposerAttachments: () => ({
    orderedAttachments: currentAttachedImages.map(({ id }) => ({
      kind: "image" as const,
      clientId: id,
      item: {},
    })),
    reorderAttachments: vi.fn(),
    addExistingMedia: vi.fn(),
    removeExistingMedia: vi.fn(),
    removeImage: vi.fn(),
    removeAudio: vi.fn(),
    retryImageUpload: vi.fn(),
    retryAudioUpload: vi.fn(),
    removeTextFile: vi.fn(),
    restoreTextFile: vi.fn(),
    editTextFile: vi.fn(),
    prepareSend: (content: string) => ({ content, attachmentParts: [] }),
    clearAll: vi.fn(),
    discardAll: mockDiscardAll,
    handleItems: vi.fn(),
    attachPastedText: vi.fn(),
    dropAvailability: { enabled: true },
    getPendingKeys: () => [],
    flushPendingDeleteKeys: vi.fn(),
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      client_image_resize_effective: true,
      settings: {
        chat: { composer_text_draft_persistence_enabled: true },
        attachments: { long_text_paste_auto_attach_threshold_bytes: null, client_image_resize_enabled: true },
      },
    },
    isLoading: false,
  }),
}));

interface ChatInputMockProps {
  inputValue: string;
  onInputChange: (value: string) => void;
}

vi.mock("@/features/chat/components/ChatInput", () => {
  const MockChatInput = forwardRef<HTMLTextAreaElement, ChatInputMockProps>(({ inputValue, onInputChange }, ref) => (
    <textarea
      data-testid="composer-textarea"
      ref={ref}
      value={inputValue}
      onChange={(e) => onInputChange(e.target.value)}
    />
  ));
  MockChatInput.displayName = "MockChatInput";
  return { ChatInput: MockChatInput };
});

vi.mock("@/features/chat/components/ChatActions", () => ({
  ChatActions: ({ send }: { send: { onSendMessage: () => void } }) => (
    <button type="button" onClick={send.onSendMessage}>
      send
    </button>
  ),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

// --- helpers ---

const defaultExportFormat: ChatExportFormat = "json";
const defaultSelectedRole: ChatAuthoringMode = "user";

const baseProps = {
  onSendMessage: vi.fn((_message, _attachmentParts, onAdmitted: () => void) => onAdmitted()),
  onStopMessage: vi.fn(),
  onExport: vi.fn(),
  onFormatChange: vi.fn(),
  isLoading: false,
  messages: [],
  exportFormat: defaultExportFormat,
  selectedRole: defaultSelectedRole,
  onRoleChange: vi.fn(),
};

// Reads dirty from real Provider for assertion
const DirtyReader = ({ onRead }: { onRead: (v: { hasText: boolean; hasImages: boolean }) => void }) => {
  const { dirty } = useComposerDirty();
  onRead(dirty);
  return null;
};

// Exposes triggerReset so tests can fire it
const ResetTrigger = ({ onMount }: { onMount: (fn: () => void) => void }) => {
  const { triggerReset } = useTempChatReset();
  onMount(triggerReset);
  return null;
};

// Exposes discardDraft so tests can fire it
const DiscardTrigger = ({ onMount }: { onMount: (fn: () => void) => void }) => {
  const { discardDraft } = useComposerDirty();
  onMount(discardDraft);
  return null;
};

const renderWithProviders = (children: ReactNode) =>
  render(
    <ComposerDirtyProvider>
      <TempChatResetProvider>{children}</TempChatResetProvider>
    </ComposerDirtyProvider>,
  );

// Full provider tree matching MainLayout: ComposerDirty > SaveAction > Reset > NavigationGuard
const renderWithGuard = (children: ReactNode) =>
  render(
    <ComposerDirtyProvider>
      <TempChatSaveActionProvider>
        <TempChatResetProvider>
          <TempChatNavigationGuardProvider>{children}</TempChatNavigationGuardProvider>
        </TempChatResetProvider>
      </TempChatSaveActionProvider>
    </ComposerDirtyProvider>,
  );

// Triggers confirmNavigation
const GuardTrigger = ({ onNavigate }: { onNavigate: () => void }) => {
  const { confirmNavigation } = useTempChatNavigationGuard();
  return (
    <button type="button" onClick={() => confirmNavigation(onNavigate)}>
      navigate
    </button>
  );
};

// Sets dirty.hasImages=true directly via context (bypasses ChatComposer's useEffect)
const SetDirtyImages = () => {
  const { setDirty } = useComposerDirty();
  return (
    <button type="button" onClick={() => setDirty({ hasText: false, hasImages: true })}>
      set dirty images
    </button>
  );
};

describe("ChatComposer dirty state (J2)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentAttachedImages = [];
  });

  it("sets hasText=true when user types in the textarea", async () => {
    const user = userEvent.setup();
    let captured = { hasText: false, hasImages: false };

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <DirtyReader
          onRead={(v) => {
            captured = v;
          }}
        />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "hello");

    expect(captured.hasText).toBe(true);
    expect(captured.hasImages).toBe(false);
  });

  it("sets hasText=false after clearing the textarea", async () => {
    const user = userEvent.setup();
    let captured = { hasText: false, hasImages: false };

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <DirtyReader
          onRead={(v) => {
            captured = v;
          }}
        />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "hello");
    expect(captured.hasText).toBe(true);

    await user.clear(screen.getByTestId("composer-textarea"));
    expect(captured.hasText).toBe(false);
  });

  it("keeps the dirty marker when send is blocked before admission", async () => {
    const user = userEvent.setup();
    const blockedProps = { ...baseProps, onSendMessage: vi.fn() };
    let captured = { hasText: false, hasImages: false };

    renderWithProviders(
      <>
        <ChatComposer {...blockedProps} />
        <DirtyReader
          onRead={(value) => {
            captured = value;
          }}
        />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "retained draft");
    await user.click(screen.getByRole("button", { name: "send" }));

    expect(blockedProps.onSendMessage).toHaveBeenCalledWith("retained draft", undefined, expect.any(Function));
    expect(screen.getByTestId("composer-textarea")).toHaveValue("retained draft");
    expect(captured).toEqual({ hasText: true, hasImages: false });
  });

  it("clears dirty state on unmount so stale state does not leak", async () => {
    const user = userEvent.setup();
    // Use a ref-style object so DirtyReader can update it after unmount check
    const captured = { hasText: false, hasImages: false };

    // Toggle controls visibility of ChatComposer within the same Provider tree
    const { rerender } = render(
      <ComposerDirtyProvider>
        <TempChatResetProvider>
          <ChatComposer {...baseProps} />
        </TempChatResetProvider>
        <DirtyReader
          onRead={(v) => {
            captured.hasText = v.hasText;
            captured.hasImages = v.hasImages;
          }}
        />
      </ComposerDirtyProvider>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "hello");
    expect(captured.hasText).toBe(true);

    // Unmount only ChatComposer by re-rendering without it
    act(() => {
      rerender(
        <ComposerDirtyProvider>
          <TempChatResetProvider>{null}</TempChatResetProvider>
          <DirtyReader
            onRead={(v) => {
              captured.hasText = v.hasText;
              captured.hasImages = v.hasImages;
            }}
          />
        </ComposerDirtyProvider>,
      );
    });

    expect(captured.hasText).toBe(false);
    expect(captured.hasImages).toBe(false);
  });
});

describe("ChatComposer discardComposerDraft (J5)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentAttachedImages = [];
  });

  it("discards draft via draft discard handler and clears input", async () => {
    const user = userEvent.setup();

    let discard!: () => void;

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <DiscardTrigger
          onMount={(fn) => {
            discard = fn;
          }}
        />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "hello");
    expect(screen.getByTestId("composer-textarea")).toHaveValue("hello");

    act(() => {
      discard();
    });

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("composer-textarea")).toHaveValue("");
  });

  it("discards draft via TempChat reset handler and clears input", async () => {
    const user = userEvent.setup();

    let triggerReset!: () => void;

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <ResetTrigger
          onMount={(fn) => {
            triggerReset = fn;
          }}
        />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "typed text");
    expect(screen.getByTestId("composer-textarea")).toHaveValue("typed text");

    act(() => {
      triggerReset();
    });

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("composer-textarea")).toHaveValue("");
  });

  it("delegates draft discard to the attachment state owner", () => {
    let discard!: () => void;

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <DiscardTrigger
          onMount={(fn) => {
            discard = fn;
          }}
        />
      </>,
    );

    act(() => {
      discard();
    });

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
  });

  it("delegates discard even when the composer has no attachments", () => {
    let discard!: () => void;

    renderWithProviders(
      <>
        <ChatComposer {...baseProps} />
        <DiscardTrigger
          onMount={(fn) => {
            discard = fn;
          }}
        />
      </>,
    );

    act(() => {
      discard();
    });

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
  });
});

describe("NavigationGuard + ChatComposer integration: deletePendingKeys on confirm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentAttachedImages = [];
  });

  it("discards attachments when user confirms navigation with images attached", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();

    renderWithGuard(
      <>
        <ChatComposer {...baseProps} />
        <SetDirtyImages />
        <GuardTrigger onNavigate={onNavigate} />
      </>,
    );

    // Simulate image attached (dirty.hasImages=true via context)
    await user.click(screen.getByRole("button", { name: "set dirty images" }));

    // Try to navigate — guard should intercept
    await user.click(screen.getByRole("button", { name: "navigate" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();

    // Confirm discard
    await user.click(screen.getByText("chat.actions.discardDraftConfirm"));

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("discards attachments when user confirms navigation with text and images", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();

    renderWithGuard(
      <>
        <ChatComposer {...baseProps} />
        <SetDirtyImages />
        <GuardTrigger onNavigate={onNavigate} />
      </>,
    );

    await user.type(screen.getByTestId("composer-textarea"), "hello");
    await user.click(screen.getByRole("button", { name: "set dirty images" }));

    await user.click(screen.getByRole("button", { name: "navigate" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();

    await user.click(screen.getByText("chat.actions.discardDraftConfirm"));

    expect(mockDiscardAll).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("composer-textarea")).toHaveValue("");
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });
});
