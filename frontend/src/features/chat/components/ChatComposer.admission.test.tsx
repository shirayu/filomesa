import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { forwardRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createDraftQuestion, createEmptyDraft } from "@/features/chat/decision/decisionDraft";
import { DECISION_PHASE, type DecisionAction } from "@/features/chat/decision/useDecisionAction";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import type { ChatComposerProps } from "./ChatComposer";
import { ChatComposer } from "./ChatComposer";

const { attachmentPart, pendingKeys, clearAll, setDirty, flushPendingDeleteKeys } = vi.hoisted(() => ({
  attachmentPart: {
    type: "text_attachment" as const,
    filename: "draft.txt",
    text: "attachment draft",
  },
  pendingKeys: ["11111111-1111-4111-8111-111111111111"],
  clearAll: vi.fn(),
  setDirty: vi.fn(),
  flushPendingDeleteKeys: vi.fn(),
}));
vi.mock("@/components/ui/modal-activity", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/modal-activity")>()),
  useModalActivity: () => ({ isModalActive: false }),
}));
vi.mock("@/features/chat/attachments/ImageDropProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/chat/attachments/ImageDropProvider")>()),
  useImageDropTarget: () => ({ isTargeted: false, isAvailable: false }),
}));
vi.mock("@/features/chat/hooks/clientImageResizeStrategy", () => ({
  useClientImageResizeStrategy: () => undefined,
}));
vi.mock("@/features/chat/hooks/useComposerAttachments", () => ({
  useComposerAttachments: () => ({
    orderedAttachments: [{ kind: "text", clientId: "text-1", item: { clientId: "text-1", filename: "draft.txt" } }],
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
    prepareSend: (content: string) => ({ content, attachmentParts: [attachmentPart] }),
    clearAll,
    discardAll: vi.fn(),
    handleItems: vi.fn(),
    attachPastedText: vi.fn(),
    dropAvailability: { available: true },
    getPendingKeys: () => pendingKeys,
    flushPendingDeleteKeys,
  }),
}));
vi.mock("@/features/chat/hooks/useComposerTextHandlers", () => ({
  useComposerTextHandlers: () => ({ handlePasteText: vi.fn(), handleRestoreTextFile: vi.fn() }),
}));
vi.mock("@/features/chat/components/ComposerAttachmentPreviews", () => ({
  ComposerAttachmentPreviews: ({ orderedItems }: { orderedItems: Array<{ item: { filename: string } }> }) => (
    <span>{orderedItems[0]?.item.filename}</span>
  ),
}));
vi.mock("@/features/chat/components/ChatInput", () => ({
  ChatInput: forwardRef<
    HTMLTextAreaElement,
    {
      inputValue: string;
      onInputChange: (value: string) => void;
      onSendMessage: () => void;
      canSend?: boolean;
      isLoading: boolean;
    }
  >(({ inputValue, onInputChange, onSendMessage, canSend, isLoading }, ref) => (
    <>
      <textarea
        ref={ref}
        aria-label="composer"
        value={inputValue}
        onChange={(event) => onInputChange(event.target.value)}
      />
      <button type="button" onClick={onSendMessage} disabled={canSend === false || isLoading}>
        send
      </button>
    </>
  )),
}));
vi.mock("@/features/chat/import-export/useChatExportDropHandler", () => ({
  useChatExportDropHandler: () => ({
    pendingExportDrop: null,
    handleChatExportFileDrop: vi.fn(),
    clearPendingDrop: vi.fn(),
  }),
}));
vi.mock("@/hooks/useComposerDirty", () => ({
  useComposerDirty: () => ({ setDirty, registerDraftDiscardHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({ registerResetHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: { settings: { chat: {}, attachments: {} } }, isLoading: false }),
}));

const messages = [
  {
    id: buildMessageId("visible-message"),
    role: "user" as const,
    parts: [{ type: "text" as const, text: "visible" }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: "2026-08-11T00:00:00Z",
  },
];
const createProps = (
  onSendMessage: ChatComposerProps["commands"]["onSendMessage"],
  overrides?: { isPreparing?: boolean; onCancelSendPreparation?: () => void },
): ChatComposerProps => ({
  identity: { userId: null, chatBoundaryKey: CHAT_BOUNDARY_KEYS.new },
  conversation: { messages, contextUsage: { status: "unknown", reasonKey: "windowUnknown" } },
  authoring: {
    selectedRole: "user" as const,
    isLoading: false,
    isPreparing: overrides?.isPreparing,
    onRoleChange: vi.fn(),
  },
  commands: { onSendMessage, onCancelSendPreparation: overrides?.onCancelSendPreparation, onStopMessage: vi.fn() },
  transfer: {},
});

describe("ChatComposer send admission", () => {
  beforeEach(() => vi.clearAllMocks());

  it("retains text, attachment preview, pending media ownership, and dirty state before admission", async () => {
    const user = userEvent.setup();
    const onSendMessage = vi.fn();
    render(<ChatComposer {...createProps(onSendMessage)} />);

    await user.type(screen.getByRole("textbox", { name: "composer" }), "retained draft");
    await user.click(screen.getByRole("button", { name: "send" }));

    expect(onSendMessage).toHaveBeenCalledWith("retained draft", [attachmentPart], expect.any(Function));
    expect(screen.getByRole("textbox", { name: "composer" })).toHaveValue("retained draft");
    expect(screen.getByText("draft.txt")).toBeInTheDocument();
    expect(clearAll).not.toHaveBeenCalled();
    expect(setDirty).toHaveBeenLastCalledWith({ hasText: true, hasImages: true });
    fireEvent(window, new Event("pagehide"));
    expect(flushPendingDeleteKeys).toHaveBeenCalledWith(pendingKeys);
  });

  it("preserves the same draft when the canonical message tree is replaced", async () => {
    const user = userEvent.setup();
    const props = createProps(vi.fn());
    const { rerender } = render(<ChatComposer {...props} />);
    await user.type(screen.getByRole("textbox", { name: "composer" }), "canonical-safe draft");

    rerender(
      <ChatComposer
        {...props}
        conversation={{
          messages: [{ ...messages[0]!, id: buildMessageId("canonical-replacement") }],
          contextUsage: { status: "unknown", reasonKey: "windowUnknown" },
        }}
      />,
    );

    expect(screen.getByRole("textbox", { name: "composer" })).toHaveValue("canonical-safe draft");
    expect(screen.getByText("draft.txt")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "send" }));
    expect(props.commands.onSendMessage).toHaveBeenCalledWith(
      "canonical-safe draft",
      [attachmentPart],
      expect.any(Function),
    );
  });

  it("keeps Composer input editable but disables Send during canonical recovery", async () => {
    const user = userEvent.setup();
    const props = createProps(vi.fn());
    props.authoring.persistedMutationUnavailableReason = "Review the newer chat update before changing this chat.";
    render(<ChatComposer {...props} />);

    const textarea = screen.getByRole("textbox", { name: "composer" });
    await user.type(textarea, "preserved draft");

    expect(textarea).toHaveValue("preserved draft");
    expect(screen.getByRole("button", { name: "send" })).toBeDisabled();
    expect(props.commands.onSendMessage).not.toHaveBeenCalled();
  });

  it("shows an accessible preparation cancel action and blocks duplicate sends", async () => {
    const user = userEvent.setup();
    const onSendMessage = vi.fn();
    const onCancelSendPreparation = vi.fn();
    render(<ChatComposer {...createProps(onSendMessage, { isPreparing: true, onCancelSendPreparation })} />);

    expect(screen.getByRole("status")).toHaveTextContent("Preparing message...");
    const cancelButton = screen.getByRole("button", { name: "Cancel preparation" });
    expect(cancelButton).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "send" })).toBeDisabled();
    await user.click(cancelButton);
    expect(onCancelSendPreparation).toHaveBeenCalledOnce();
    expect(onSendMessage).not.toHaveBeenCalled();
  });

  it("replaces the chat input with the Decision form and never drops an unsupported attachment on its own", async () => {
    const user = userEvent.setup();
    const model = trustedWireModelId("llama/decider");
    const run = vi.fn();
    const decision: DecisionAction = {
      isTempMode: false,
      openReuse: vi.fn(),
      clearInputs: vi.fn(),
      reuseImageCount: 0,
      draft: { ...createEmptyDraft(model), stateText: "state", questions: [createDraftQuestion("noul", "Is it?")] },
      setDraft: vi.fn(),
      decisionModels: [],
      modelCatalogStatus: "empty",
      phase: DECISION_PHASE.IDLE,
      issues: [],
      isBusy: false,
      unavailableReason: undefined,
      isModelUnavailable: false,
      isContentLoading: false,
      hasUnsavedResult: false,
      run,
      retrySave: vi.fn(),
      discardResult: vi.fn(),
    };
    render(<ChatComposer {...createProps(vi.fn())} decision={decision} />);

    expect(screen.queryByRole("textbox", { name: "composer" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "send" })).not.toBeInTheDocument();
    expect(screen.getByTestId("decision-panel")).toBeInTheDocument();
    expect(screen.getByText("draft.txt")).toBeInTheDocument();
    const actions = screen.getByTestId("decision-panel-actions");
    expect(actions).toContainElement(screen.getByRole("button", { name: "Add attachment" }));
    expect(document.querySelectorAll("#file-attachment-input")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Run decision" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Run decision" }));

    expect(run).not.toHaveBeenCalled();
    expect(clearAll).not.toHaveBeenCalled();
    expect(screen.getByText("draft.txt")).toBeInTheDocument();
  });
});
