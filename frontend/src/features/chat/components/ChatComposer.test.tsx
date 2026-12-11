import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef, forwardRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModalActivityProvider, useRegisterModalActivity } from "@/components/ui/modal-activity";
import { ImageDropProvider } from "@/features/chat/attachments/ImageDropProvider";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatExportFormat } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { TestChatComposer as ChatComposer, type ChatComposerHandle } from "./__tests__/fixtures/TestChatComposer";
import { mockChatComposerImportData } from "./ChatComposer.test-fixtures";

const ActiveModal = () => {
  useRegisterModalActivity();
  return null;
};

const mockFlushPendingDeleteKeys = vi.fn();
const mockDeletePendingKeys = vi.fn();
const mockParseChatImportFile = vi.fn();
let mockSetting: {
  client_image_resize_effective: boolean;
  temporary_attachment_retention_hours: number;
  settings: {
    chat: { composer_text_draft_persistence_enabled: boolean };
    attachments: {
      long_text_paste_auto_attach_threshold_bytes: ReturnType<typeof trustedByteSize> | null;
      client_image_resize_enabled: boolean;
    };
  };
} = {
  client_image_resize_effective: true,
  temporary_attachment_retention_hours: 24,
  settings: {
    chat: { composer_text_draft_persistence_enabled: true },
    attachments: {
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(10),
      client_image_resize_enabled: true,
    },
  },
};

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: mockSetting,
    isLoading: false,
  }),
}));

vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({
    registerResetHandler: vi.fn().mockReturnValue(vi.fn()),
    triggerReset: vi.fn(),
  }),
}));

vi.mock("@/hooks/useComposerDirty", () => ({
  useComposerDirty: () => ({
    dirty: { hasText: false, hasImages: false },
    setDirty: vi.fn(),
    discardDraft: vi.fn(),
    registerDraftDiscardHandler: vi.fn().mockReturnValue(vi.fn()),
  }),
}));

vi.mock("@/features/chat/hooks/usePendingMediaCleanup", () => ({
  usePendingMediaCleanup: () => ({
    deletePendingKeys: mockDeletePendingKeys,
    flushPendingDeleteKeys: mockFlushPendingDeleteKeys,
  }),
}));

vi.mock("@/features/chat/import-export/chatImportParser", () => ({
  parseChatImportFile: (file: File) => mockParseChatImportFile(file),
}));

interface ChatInputMockProps {
  inputValue: string;
  onInputChange: (value: string) => void;
  onSendMessage: () => void;
  onPasteText?: (text: string) => boolean;
  isLoading: boolean;
  canSend?: boolean;
}

vi.mock("@/features/chat/components/ChatInput", () => {
  const MockChatInput = forwardRef<HTMLTextAreaElement, ChatInputMockProps>(
    ({ inputValue, onInputChange, onSendMessage, onPasteText, isLoading, canSend }, ref) => {
      const paste = (text: string) => {
        if (!onPasteText?.(text)) onInputChange(text);
      };
      return (
        <div data-testid="chat-input">
          <textarea data-testid="composer-textarea" ref={ref} readOnly value={inputValue} />
          <button type="button" onClick={() => onInputChange("updated value")} disabled={isLoading}>
            change input
          </button>
          <button type="button" onClick={() => paste("short")} disabled={isLoading}>
            paste short
          </button>
          <button type="button" onClick={() => paste("long pasted text")} disabled={isLoading}>
            paste long
          </button>
          <button type="button" onClick={onSendMessage} disabled={isLoading || canSend === false}>
            send from input
          </button>
        </div>
      );
    },
  );
  MockChatInput.displayName = "MockChatInput";
  return { ChatInput: MockChatInput };
});

interface ChatActionsMockProps {
  send: {
    onSendMessage: () => void;
    onStopMessage: () => void;
  };
  transfer: {
    onImport?: (file: File) => Promise<void>;
  };
  role: {
    selectedRole: ChatAuthoringMode;
    onRoleChange: (role: ChatAuthoringMode) => void;
  };
}

vi.mock("@/features/chat/components/ChatActions", () => ({
  ChatActions: ({ send, transfer, role }: ChatActionsMockProps) => (
    <div data-testid="chat-actions">
      <button type="button" onClick={send.onSendMessage}>
        send
      </button>
      <button type="button" onClick={send.onStopMessage}>
        stop
      </button>
      <button type="button" onClick={() => role.onRoleChange("assistant")}>
        change role
      </button>
      {transfer.onImport ? (
        <button
          type="button"
          onClick={() => {
            void transfer.onImport?.(new File([], "import.json"));
          }}
        >
          import
        </button>
      ) : null}
      <span data-testid="role-value">{role.selectedRole}</span>
    </div>
  ),
}));

const mockMessages: Message[] = [
  {
    id: buildMessageId("1"),
    role: "user",
    parts: [{ type: "text", text: "Hello" }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: new Date().toISOString(),
    isStreaming: false,
  },
];

const defaultExportFormat: ChatExportFormat = "json";
const defaultSelectedRole: ChatAuthoringMode = "user";

const createProps = () => ({
  onSendMessage: vi.fn((_message, _attachmentParts, onAdmitted: () => void) => onAdmitted()),
  onStopMessage: vi.fn(),
  onExport: vi.fn(),
  onFormatChange: vi.fn(),
  onImport: vi.fn(),
  isLoading: false,
  messages: mockMessages,
  exportFormat: defaultExportFormat,
  selectedRole: defaultSelectedRole,
  onRoleChange: vi.fn(),
});

const renderDroppableComposer = (props = createProps()) =>
  render(
    <ModalActivityProvider>
      <ImageDropProvider>
        <ChatComposer {...props} />
      </ImageDropProvider>
    </ModalActivityProvider>,
  );

const dropFileOntoWindow = (file: File) =>
  fireEvent.drop(window, { dataTransfer: { files: [file], types: ["Files"] } });

const dragFileEnterWindow = async () => {
  await act(async () => {
    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
  });
};

describe("ChatComposer", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSetting = {
      client_image_resize_effective: true,
      temporary_attachment_retention_hours: 24,
      settings: {
        chat: { composer_text_draft_persistence_enabled: true },
        attachments: {
          long_text_paste_auto_attach_threshold_bytes: trustedByteSize(10),
          client_image_resize_enabled: true,
        },
      },
    };
    mockParseChatImportFile.mockResolvedValue(mockChatComposerImportData);
  });

  it("renders ChatInput and ChatActions", () => {
    const props = createProps();
    render(<ChatComposer {...props} />);

    expect(screen.getByTestId("chat-input")).toBeInTheDocument();
    expect(screen.getByTestId("chat-actions")).toBeInTheDocument();
  });

  it("sends updated input value", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("change input"));
    await user.click(screen.getByText("send from input"));

    expect(props.onSendMessage).toHaveBeenCalledWith("updated value", undefined, expect.any(Function));
  });

  it("clears input after sending", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("change input"));
    await user.click(screen.getByText("send from input"));

    expect(screen.getByTestId("composer-textarea")).toHaveValue("");
  });

  it("invokes ChatActions callbacks", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("send"));
    await user.click(screen.getByText("stop"));
    await user.click(screen.getByText("change role"));
    await user.click(screen.getByText("import"));

    expect(props.onSendMessage).not.toHaveBeenCalled();
    expect(props.onStopMessage).toHaveBeenCalledTimes(1);
    expect(props.onRoleChange).toHaveBeenCalledWith("assistant");
    expect(props.onImport).toHaveBeenCalledTimes(1);
  });

  it("merges custom className", () => {
    const props = createProps();
    const { container } = render(<ChatComposer {...props} className="bg-red-500" />);
    if (!(container.firstChild instanceof HTMLElement)) throw new Error("composer root is missing");
    const root = container.firstChild;

    expect(root).toHaveClass("relative");
    expect(root).toHaveClass("bg-red-500");
  });

  it("forwards textareaRef to ChatInput", () => {
    const props = createProps();
    const textareaRef = createRef<HTMLTextAreaElement>();
    render(<ChatComposer {...props} textareaRef={textareaRef} />);

    expect(textareaRef.current).toBeInstanceOf(HTMLTextAreaElement);
  });

  it("fillText via ref updates the input value", async () => {
    const props = createProps();
    const composerRef = createRef<ChatComposerHandle>();
    render(<ChatComposer ref={composerRef} {...props} />);

    await act(async () => {
      composerRef.current?.fillText("injected text");
    });

    expect(screen.getByDisplayValue("injected text")).toBeInTheDocument();
  });

  it("converts pasted text at the threshold into a text attachment and sends it without body text", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("paste long"));

    expect(await screen.findByText("pasted-text.txt")).toBeInTheDocument();
    expect(screen.getByTestId("composer-textarea")).toHaveValue("");

    await user.click(screen.getByText("send from input"));

    expect(props.onSendMessage).toHaveBeenCalledWith(
      "",
      [
        expect.objectContaining({
          type: "text_attachment",
          filename: "pasted-text.txt",
          text: "long pasted text",
        }),
      ],
      expect.any(Function),
    );
  });

  it("keeps pasted text in the body when the threshold is disabled", async () => {
    mockSetting = {
      ...mockSetting,
      settings: {
        ...mockSetting.settings,
        attachments: { ...mockSetting.settings.attachments, long_text_paste_auto_attach_threshold_bytes: null },
      },
    };
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("paste long"));

    expect(screen.queryByText("pasted-text.txt")).not.toBeInTheDocument();
    expect(screen.getByTestId("composer-textarea")).toHaveValue("long pasted text");
  });

  it("keeps short pasted text in the body", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("paste short"));

    expect(screen.queryByText("pasted-text.txt")).not.toBeInTheDocument();
    expect(screen.getByTestId("composer-textarea")).toHaveValue("short");
  });

  it("restores a draft text attachment back to message text", async () => {
    const user = userEvent.setup();
    const props = createProps();
    render(<ChatComposer {...props} />);

    await user.click(screen.getByText("paste long"));
    await user.click(await screen.findByRole("button", { name: /back to message text/ }));

    expect(screen.queryByText("pasted-text.txt")).not.toBeInTheDocument();
    expect(screen.getByTestId("composer-textarea")).toHaveValue("long pasted text");
  });

  it("handles drag and drop of files", async () => {
    const props = createProps();
    renderDroppableComposer(props);
    const file = new File(["hello"], "hello.png", { type: "image/png" });

    await dragFileEnterWindow();

    expect(screen.getByText("Drop images here to attach")).toBeInTheDocument();
    expect(screen.getByLabelText("Chat composer")).toHaveClass("ring-amber-500");
    expect(screen.getByTestId("image-drop-dimming-overlay")).toBeInTheDocument();

    await act(async () => {
      dropFileOntoWindow(file);
    });

    expect(screen.queryByText("Drop images here to attach")).not.toBeInTheDocument();
  });

  it("asks whether to import or attach a dropped chat export file", async () => {
    const user = userEvent.setup();
    const props = { ...createProps(), onImportData: vi.fn().mockResolvedValue(undefined) };
    renderDroppableComposer(props);
    dropFileOntoWindow(new File(["chat export"], "session.toml", { type: "text/plain" }));

    expect(await screen.findByText("Chat session file detected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Import as chat" }));

    await waitFor(() => expect(props.onImportData).toHaveBeenCalledWith(mockChatComposerImportData));
    expect(props.onImport).not.toHaveBeenCalled();
    expect(screen.queryByText("Chat session file detected")).not.toBeInTheDocument();
  });

  it("imports a dropped ZIP as a raw file without offering text attachment", async () => {
    const user = userEvent.setup();
    const props = { ...createProps(), onImportData: vi.fn().mockResolvedValue(undefined) };
    const file = new File(["chat export"], "session.ZIP", { type: "application/zip" });
    renderDroppableComposer(props);
    dropFileOntoWindow(file);

    expect(await screen.findByText("Chat session file detected")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Attach as file" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Import as chat" }));

    await waitFor(() => expect(props.onImport).toHaveBeenCalledWith(file));
    expect(props.onImportData).not.toHaveBeenCalled();
    expect(mockParseChatImportFile).not.toHaveBeenCalled();
  });

  it("attaches a dropped chat export file when attach is selected", async () => {
    const user = userEvent.setup();
    renderDroppableComposer();
    dropFileOntoWindow(new File(["chat export"], "session.toml", { type: "text/plain" }));

    expect(await screen.findByText("Chat session file detected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Attach as file" }));

    expect(await screen.findByText("session.toml")).toBeInTheDocument();
  });

  it("flushes pending media on pagehide and beforeunload", () => {
    const props = createProps();
    render(<ChatComposer {...props} />);

    fireEvent(window, new Event("pagehide"));
    fireEvent(window, new Event("beforeunload"));

    expect(mockFlushPendingDeleteKeys).toHaveBeenCalledTimes(2);
    expect(mockFlushPendingDeleteKeys).toHaveBeenNthCalledWith(1, []);
    expect(mockFlushPendingDeleteKeys).toHaveBeenNthCalledWith(2, []);
  });

  it("keeps drag and drop available when only image attachments are disabled", async () => {
    const props = createProps();
    render(
      <ModalActivityProvider>
        <ImageDropProvider>
          <ChatComposer {...props} imageAttachDisabled={true} />
        </ImageDropProvider>
      </ModalActivityProvider>,
    );

    await act(async () => {
      fireEvent.dragEnter(window, {
        dataTransfer: {
          types: ["Files"],
        },
      });
    });

    expect(screen.getByRole("status")).toHaveTextContent("Drop images here to attach");
    expect(screen.getByLabelText("Chat composer")).toHaveClass("ring-amber-500");
  });
  describe("blocked while a Sheet/Dialog is open (useModalActivity)", () => {
    it("disables Enter-triggered send while any modal is active", async () => {
      const user = userEvent.setup();
      const props = createProps();
      render(
        <ModalActivityProvider>
          <ChatComposer {...props} />
          <ActiveModal />
        </ModalActivityProvider>,
      );

      await user.click(screen.getByText("change input"));
      await user.click(screen.getByText("send from input"));

      expect(props.onSendMessage).not.toHaveBeenCalled();
    });

    it("re-enables send once the modal closes", async () => {
      const user = userEvent.setup();
      const props = createProps();
      const { rerender } = render(
        <ModalActivityProvider>
          <ChatComposer {...props} />
          <ActiveModal />
        </ModalActivityProvider>,
      );

      await user.click(screen.getByText("change input"));

      rerender(
        <ModalActivityProvider>
          <ChatComposer {...props} />
        </ModalActivityProvider>,
      );

      await user.click(screen.getByText("send from input"));

      expect(props.onSendMessage).toHaveBeenCalledTimes(1);
    });
  });
});
