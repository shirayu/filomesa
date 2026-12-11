import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { STORAGE_KEYS } from "@/constants/cache";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { getSessionStorageValue, removeSessionStorageValue } from "@/services/storage";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { ChatComposer, type ChatComposerProps } from "./ChatComposer";

const mocks = vi.hoisted(() => ({
  setting: {
    temporary_attachment_retention_hours: 24,
    settings: {
      chat: { composer_text_draft_persistence_enabled: true },
      attachments: { long_text_paste_auto_attach_threshold_bytes: null, client_image_resize_enabled: true },
    },
  },
}));

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/components/ui/modal-activity", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/modal-activity")>()),
  useModalActivity: () => ({ isModalActive: false }),
}));
vi.mock("@/features/chat/attachments/ImageDropProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/chat/attachments/ImageDropProvider")>()),
  useImageDropTarget: () => ({ isTargeted: false, isAvailable: false }),
}));
vi.mock("@/features/chat/hooks/clientImageResizeStrategy", () => ({ useClientImageResizeStrategy: () => undefined }));
vi.mock("@/features/chat/import-export/useChatExportDropHandler", () => ({
  useChatExportDropHandler: () => ({
    pendingExportDrop: null,
    handleChatExportFileDrop: vi.fn(),
    clearPendingDrop: vi.fn(),
  }),
}));
vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({ registerResetHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useComposerDirty", () => ({
  useComposerDirty: () => ({ setDirty: vi.fn(), registerDraftDiscardHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: mocks.setting, isLoading: false }),
}));
vi.mock("@/features/chat/hooks/useComposerTextHandlers", () => ({
  useComposerTextHandlers: () => ({ handlePasteText: vi.fn(), handleRestoreTextFile: vi.fn() }),
}));
vi.mock("@/features/chat/hooks/useComposerAttachments", () => ({
  useComposerAttachments: () => ({
    orderedAttachments: [],
    reorderAttachments: vi.fn(),
    addExistingMedia: vi.fn(),
    removeExistingMedia: vi.fn(),
    removeAudio: vi.fn(),
    removeImage: vi.fn(),
    retryAudioUpload: vi.fn(),
    retryImageUpload: vi.fn(),
    removeTextFile: vi.fn(),
    restoreTextFile: vi.fn(),
    editTextFile: vi.fn(),
    prepareSend: (content: string) => ({ content, attachmentParts: [] }),
    clearAll: vi.fn(),
    discardAll: vi.fn(),
    handleItems: vi.fn(),
    attachPastedText: vi.fn(),
    dropAvailability: { available: true },
    isAtImageLimit: false,
    getPendingKeys: () => [],
    flushPendingDeleteKeys: vi.fn(),
  }),
}));
vi.mock("@/features/chat/components/ChatComposerFooter", () => ({
  ChatComposerFooter: ({
    slots,
  }: {
    slots: { input: { inputValue: string; onInputChange: (value: string) => void } };
  }) => (
    <>
      <textarea
        data-testid="composer-textarea"
        value={slots.input.inputValue}
        onChange={(event) => slots.input.onInputChange(event.target.value)}
      />
      <button type="button" onClick={() => slots.input.onInputChange("updated value")}>
        change input
      </button>
    </>
  ),
}));

const createProps = (overrides: Partial<ChatComposerProps> = {}): ChatComposerProps => ({
  identity: {
    userId: buildUserId("draft-user"),
    chatBoundaryKey: createSessionChatBoundaryKey(buildSessionId("draft-session")),
  },
  conversation: { messages: [], contextUsage: { status: "unknown", reasonKey: "windowUnknown" } },
  authoring: { selectedRole: "user", isLoading: false, onRoleChange: vi.fn() },
  commands: { onSendMessage: vi.fn(), onStopMessage: vi.fn() },
  transfer: {},
  ...overrides,
});

const setNavigationType = (type: string) => {
  Object.defineProperty(performance, "getEntriesByType", {
    configurable: true,
    value: () => [{ type }],
  });
};

describe("ChatComposer text draft persistence", () => {
  beforeEach(() => {
    mocks.setting.settings.chat.composer_text_draft_persistence_enabled = true;
    removeSessionStorageValue(STORAGE_KEYS.COMPOSER_TEXT_DRAFT);
    setNavigationType("navigate");
  });

  it("restores a matching draft only during a hard reload", async () => {
    const user = userEvent.setup();
    const props = createProps();
    const first = render(<ChatComposer {...props} />);

    await user.click(screen.getByRole("button", { name: "change input" }));
    first.unmount();
    setNavigationType("reload");
    render(<ChatComposer {...props} />);

    await waitFor(() => expect(screen.getByTestId("composer-textarea")).toHaveValue("updated value"));
  });

  it("clears a draft when the user or chat boundary does not match", async () => {
    const user = userEvent.setup();
    const first = render(<ChatComposer {...createProps()} />);
    await user.click(screen.getByRole("button", { name: "change input" }));
    first.unmount();
    setNavigationType("reload");

    render(
      <ChatComposer
        {...createProps({
          identity: {
            userId: buildUserId("different-user"),
            chatBoundaryKey: createSessionChatBoundaryKey(buildSessionId("different-session")),
          },
        })}
      />,
    );

    expect(screen.getByTestId("composer-textarea")).toHaveValue("");
    expect(getSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT })).toBeNull();
  });

  it("does not persist temporary or disabled composer text", async () => {
    const user = userEvent.setup();
    mocks.setting.settings.chat.composer_text_draft_persistence_enabled = false;
    render(<ChatComposer {...createProps()} />);
    fireEvent.click(screen.getByRole("button", { name: "change input" }));
    expect(getSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT })).toBeNull();

    mocks.setting.settings.chat.composer_text_draft_persistence_enabled = true;
    render(<ChatComposer {...createProps({ authoring: { ...createProps().authoring, isTempMode: true } })} />);
    await user.click(screen.getAllByRole("button", { name: "change input" })[1]!);
    expect(getSessionStorageValue({ key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT })).toBeNull();
  });
});
