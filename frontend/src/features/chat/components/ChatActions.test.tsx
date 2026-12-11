import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import { ChatActions } from "./ChatActions";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Mock RoleSelector component
interface RoleSelectorProps {
  selectedRole: ChatAuthoringMode;
  onRoleChange: (role: ChatAuthoringMode) => void;
  disabled: boolean;
}

vi.mock("@/features/chat/components/RoleSelector", () => ({
  RoleSelector: ({ selectedRole, onRoleChange, disabled }: RoleSelectorProps) => (
    <div data-testid="role-selector">
      <button type="button" onClick={() => onRoleChange("user")} disabled={disabled}>
        Change Role
      </button>
      <span>{selectedRole}</span>
    </div>
  ),
}));

// Mock ComposerAttachMenu component (covers both attach and import affordances)
interface ComposerAttachMenuProps {
  onFilesSelected: (files: FileList) => void;
  attachmentAction?: {
    disabled?: boolean;
  };
  importAction?: {
    onImport?: (file: File) => Promise<void>;
    importDisabled?: boolean;
  };
}

vi.mock("@/features/chat/components/ComposerAttachMenu", () => ({
  ComposerAttachMenu: ({ onFilesSelected, attachmentAction, importAction }: ComposerAttachMenuProps) => {
    const { onImport, importDisabled } = importAction ?? {};
    return (
      <div>
        <button
          type="button"
          data-testid="attach-file-button"
          disabled={attachmentAction?.disabled}
          onClick={() => {
            const fileInput = document.createElement("input");
            fileInput.type = "file";
            if (!fileInput.files) throw new Error("file input list is missing");
            onFilesSelected(fileInput.files);
          }}
        >
          Attach File
        </button>
        {onImport && (
          <button
            type="button"
            data-testid="import-button"
            disabled={importDisabled}
            onClick={() => {
              void onImport(new File([], "chat.json"));
            }}
          >
            Import
          </button>
        )}
      </div>
    );
  },
}));

vi.mock("@/features/chat/components/GenerationParameterPopover", () => ({
  GenerationParameterPopover: () => <div data-testid="generation-parameter-popover-stub" />,
}));

describe("ChatActions", () => {
  type ChatActionsTestProps = {
    onSendMessage: () => void;
    onStopMessage: () => void;
    inputValue: string;
    isLoading: boolean;
    isSendDisabled?: boolean;
    sendDisabledTitle?: string;
    selectedRole: ChatAuthoringMode;
    onRoleChange: (role: ChatAuthoringMode) => void;
    onFilesSelected: (files: FileList) => void;
    onImport?: (file: File) => Promise<void>;
    attachDisabled?: boolean;
    contextUsage?: ContextUsageDisplay;
  };

  const defaultSelectedRole: ChatAuthoringMode = "user";

  const defaultProps: ChatActionsTestProps = {
    onSendMessage: vi.fn(),
    onStopMessage: vi.fn(),
    inputValue: "Test message",
    isLoading: false,
    selectedRole: defaultSelectedRole,
    onRoleChange: vi.fn(),
    onFilesSelected: vi.fn(),
    contextUsage: { status: "unknown", reasonKey: "windowUnknown" },
  };

  const makeChatActionsProps = (overrides: Partial<ChatActionsTestProps> = {}): ComponentProps<typeof ChatActions> => {
    const props = { ...defaultProps, ...overrides };
    return {
      send: {
        inputValue: props.inputValue,
        isLoading: props.isLoading,
        isSendDisabled: props.isSendDisabled,
        sendDisabledTitle: props.sendDisabledTitle,
        onSendMessage: props.onSendMessage,
        onStopMessage: props.onStopMessage,
      },
      attach: {
        disabled: props.attachDisabled,
        onFilesSelected: props.onFilesSelected,
      },
      role: {
        selectedRole: props.selectedRole,
        onRoleChange: props.onRoleChange,
      },
      transfer: {
        isLoading: props.isLoading,
        onImport: props.onImport,
      },
      contextUsage: props.contextUsage ?? { status: "unknown", reasonKey: "windowUnknown" },
    };
  };

  const renderChatActions = (overrides: Partial<ChatActionsTestProps> = {}) =>
    render(<ChatActions {...makeChatActionsProps(overrides)} />);

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("Send/Stop Button", () => {
    it("should render send button when not loading", () => {
      renderChatActions();

      const sendButton = screen.getByRole("button", { name: /send/i });
      expect(sendButton).toBeInTheDocument();
      expect(sendButton).toHaveAttribute("title", "chat.actions.send");
      expect(sendButton).not.toBeDisabled();
    });

    it("keeps a stable selector when the disabled title explains canonical recovery", () => {
      renderChatActions({
        isSendDisabled: true,
        sendDisabledTitle: "Review the newer chat update before changing this chat.",
      });

      const sendButton = screen.getByTestId("chat-send-button");
      expect(sendButton).toHaveAttribute("title", "Review the newer chat update before changing this chat.");
      expect(sendButton).toBeDisabled();
    });

    it("should render stop button when loading", () => {
      renderChatActions({ isLoading: true });

      const stopButton = screen.getByRole("button", { name: /stop/i });
      expect(stopButton).toBeInTheDocument();
      expect(stopButton).toHaveAttribute("title", "chat.actions.stop");
      expect(stopButton).not.toBeDisabled();
    });

    it("should disable send button when input is empty", () => {
      renderChatActions({ inputValue: "" });

      const sendButton = screen.getByRole("button", { name: /send/i });
      expect(sendButton).toBeDisabled();
    });

    it("should disable send button when input is whitespace only", () => {
      renderChatActions({ inputValue: "   " });

      const sendButton = screen.getByRole("button", { name: /send/i });
      expect(sendButton).toBeDisabled();
    });

    it("should call onSendMessage when send button is clicked", async () => {
      const user = userEvent.setup();
      renderChatActions();

      const sendButton = screen.getByRole("button", { name: /send/i });
      await user.click(sendButton);

      expect(defaultProps.onSendMessage).toHaveBeenCalledTimes(1);
    });

    it("should call onStopMessage when stop button is clicked", async () => {
      const user = userEvent.setup();
      renderChatActions({ isLoading: true });

      const stopButton = screen.getByRole("button", { name: /stop/i });
      await user.click(stopButton);

      expect(defaultProps.onStopMessage).toHaveBeenCalledTimes(1);
    });
  });

  describe("Import Functionality", () => {
    it("should render import button when onImport is provided and trigger handler", async () => {
      const user = userEvent.setup();
      const onImport = vi.fn();
      renderChatActions({ onImport: onImport });

      const importButton = screen.getByTestId("import-button");
      expect(importButton).toBeInTheDocument();

      await user.click(importButton);
      expect(onImport).toHaveBeenCalledTimes(1);
    });

    it("should not render import button when onImport is not provided", () => {
      renderChatActions();

      const importButton = screen.queryByTestId("import-button");
      expect(importButton).toBeNull();
    });
  });

  describe("Button States Based on Loading", () => {
    it("should show correct button states when loading", () => {
      renderChatActions({ isLoading: true });

      // Stop button should be visible
      const buttons = screen.getAllByRole("button");
      const stopButton = buttons.find((button) => button.querySelector("svg.lucide-square"));
      expect(stopButton).toBeInTheDocument();

      // Send button should not be visible
      const sendButton = buttons.find((button) => button.querySelector("svg.lucide-send"));
      expect(sendButton).toBeUndefined();
    });

    it("should show correct button states when not loading", () => {
      renderChatActions({ isLoading: false });

      // Send button should be visible
      const buttons = screen.getAllByRole("button");
      const sendButton = buttons.find((button) => button.querySelector("svg.lucide-send"));
      expect(sendButton).toBeInTheDocument();

      // Stop button should not be visible
      const stopButton = buttons.find((button) => button.querySelector("svg.lucide-square"));
      expect(stopButton).toBeUndefined();
    });
  });

  describe("Generation parameter popover", () => {
    it("does not render the popover entry point when no generation prop is passed", () => {
      renderChatActions();

      expect(screen.queryByTestId("generation-parameter-popover-stub")).not.toBeInTheDocument();
    });

    it("renders the popover entry point next to reasoning effort when a generation prop is passed", () => {
      const props = makeChatActionsProps();
      render(
        <ChatActions
          {...props}
          generation={{
            parameters: [],
            historyRange: {
              historyMessageCount: null,
              onHistoryMessageCountChange: vi.fn(),
            },
            onSetCustomValue: vi.fn(),
            onResetToRecommended: vi.fn(),
            pinning: {
              pinnedKeys: new Set(),
              onTogglePin: vi.fn(),
              isPinSaving: false,
            },
          }}
        />,
      );

      expect(screen.getByTestId("generation-parameter-popover-stub")).toBeInTheDocument();
    });
  });

  describe("AttachFileButton Integration", () => {
    it("should render attach file button", () => {
      renderChatActions();

      const attachButton = screen.getByTestId("attach-file-button");
      expect(attachButton).toBeInTheDocument();
      expect(attachButton).not.toBeDisabled();
    });

    it("should disable attach file button when isLoading or attachDisabled is true", () => {
      const { rerender } = renderChatActions({ isLoading: true });
      let attachButton = screen.getByTestId("attach-file-button");
      expect(attachButton).toBeDisabled();

      rerender(<ChatActions {...makeChatActionsProps({ attachDisabled: true })} />);
      attachButton = screen.getByTestId("attach-file-button");
      expect(attachButton).toBeDisabled();
    });

    it("should call onFilesSelected when attach file button is triggered", async () => {
      const user = userEvent.setup();
      const onFilesSelected = vi.fn();
      renderChatActions({ onFilesSelected: onFilesSelected });

      const attachButton = screen.getByTestId("attach-file-button");
      await user.click(attachButton);
      expect(onFilesSelected).toHaveBeenCalledTimes(1);
    });
  });
});
