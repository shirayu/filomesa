import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import type { FinishReason } from "@/types/api/types.gen";
import type { ChatTree } from "@/types/chat";
import { type ChatMessageItemFixtureProps, toChatMessageItemProps } from "./__tests__/fixtures/chatMessageItemProps";
import { ChatMessageItem } from "./ChatMessageItem";
import { ComposerStructuredOutputProvider } from "./continueAvailability";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("./actions", () => ({
  MessageActionBar: () => <div data-testid="message-action-bar">Action Bar</div>,
}));

vi.mock("./editors", () => ({
  InlineMessageEditor: () => <div data-testid="message-editor">Message Editor</div>,
}));

vi.mock("./branch", () => ({
  BranchToggle: () => <div data-testid="branch-toggle">Branch Toggle</div>,
}));

vi.mock("./details", () => ({
  MessageDetails: () => <div data-testid="message-details">Message Details</div>,
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (date: string) => date,
  }),
}));

const chatTree: ChatTree = { roots: [], nodeMap: new Map() };

const assistantMessage = (finishReason: FinishReason, text: string) =>
  createTestMessage({
    id: "msg-notice",
    role: "assistant",
    text,
    generation_result: { finish_reason: finishReason },
  });

const baseProps = (message: ReturnType<typeof assistantMessage>) => ({
  message,
  index: 0,
  chatTree,
  activeMessageId: null,
  isLoading: false,
  streamingMessageId: null,
  regeneratingMessageId: null,
  resendingMessageId: null,
  editingMessageId: null,
  editedContent: "",
  isSavingEdit: false,
  isDiscardDialogOpen: false,
  editTextareaRef: createRef<HTMLTextAreaElement>(),
  onSelectMessage: vi.fn(),
  onCopyMessage: vi.fn(),
  onRegenerate: vi.fn(),
  onContinue: vi.fn(),
  onResendUserMessage: vi.fn(),
  onDeleteMessage: vi.fn(),
  startEdit: vi.fn(),
  setEditedContent: vi.fn(),
  saveEdit: vi.fn(),
  saveEditWithDescendants: vi.fn(),
  saveEditAndSubmit: vi.fn(),
  cancelEdit: vi.fn(),
  confirmDiscard: vi.fn(),
  setIsDiscardDialogOpen: vi.fn(),
  handleEditContainerBlur: vi.fn(),
  registerEditFieldset: vi.fn(),
  setIsAttachMenuOpen: vi.fn(),
  setIsTextAttachmentEditorDirty: vi.fn(),
  canEditMessage: true,
});

const renderItem = (
  message: ReturnType<typeof assistantMessage>,
  overrides: Partial<ChatMessageItemFixtureProps> = {},
) => {
  const defaults = baseProps(message);
  return { defaults, ...render(<ChatMessageItem {...toChatMessageItemProps(defaults, overrides)} />) };
};

describe("ChatMessageItem finish notice", () => {
  it("shows the token-limit notice and continues the message from it", async () => {
    const user = userEvent.setup();
    const onContinue = vi.fn();
    const message = assistantMessage(FINISH_REASON.LENGTH, "partial");
    renderItem(message, { onContinue });

    expect(screen.getByText("chat.finishNotice.length")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "chat.finishNotice.continue" }));

    expect(onContinue).toHaveBeenCalledWith(expect.objectContaining({ messageId: message.id }));
  });

  it("disables continue while another generation is loading", () => {
    renderItem(assistantMessage(FINISH_REASON.LENGTH, "partial"), { isLoading: true });

    expect(screen.getByRole("button", { name: "chat.finishNotice.continue" })).toBeDisabled();
  });

  it("shows the content filter notice without a continue action", () => {
    renderItem(assistantMessage(FINISH_REASON.CONTENT_FILTER, ""));

    expect(screen.getByText("chat.finishNotice.contentFilter")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "chat.finishNotice.continue" })).not.toBeInTheDocument();
  });

  it("shows the empty response notice", () => {
    renderItem(assistantMessage(FINISH_REASON.STOP, ""));

    expect(screen.getByText("chat.finishNotice.empty")).toBeInTheDocument();
  });

  it.each([
    [FINISH_REASON.STOP, "answer"],
    [FINISH_REASON.ABORTED, ""],
  ])("shows no notice for %s", (finishReason, text) => {
    renderItem(assistantMessage(finishReason, text));

    expect(screen.queryByTestId("message-finish-notice")).not.toBeInTheDocument();
  });
});

describe("ChatMessageItem failed and interrupted answers", () => {
  const failedMessage = (text: string) =>
    createTestMessage({
      id: "msg-failed",
      role: "assistant",
      text,
      generation_result: { failure: { source: "server_observed" } },
    });

  it("retries or continues a failed answer with partial text through the existing commands", async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn();
    const onContinue = vi.fn();
    const message = failedMessage("partial");
    renderItem(message, { onRegenerate, onContinue });

    expect(screen.getByTestId("generation-outcome-badge")).toHaveTextContent("chat.generationOutcome.failed");
    expect(screen.getByText("chat.finishNotice.failed")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "chat.finishNotice.retry" }));
    expect(onRegenerate).toHaveBeenCalledExactlyOnceWith(message.id);
    expect(onContinue).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "chat.finishNotice.continue" }));
    expect(onContinue).toHaveBeenCalledWith(expect.objectContaining({ messageId: message.id }));
  });

  it("offers only retry when the failure left no answer text", () => {
    renderItem(failedMessage(" "));

    expect(screen.getByRole("button", { name: "chat.finishNotice.retry" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "chat.finishNotice.continue" })).not.toBeInTheDocument();
  });

  it("disables retry while another generation is loading", () => {
    renderItem(failedMessage(""), { isLoading: true });

    expect(screen.getByRole("button", { name: "chat.finishNotice.retry" })).toBeDisabled();
  });

  it("marks an interrupted answer with the badge alone", () => {
    renderItem(assistantMessage(FINISH_REASON.ABORTED, "partial"));

    expect(screen.getByTestId("generation-outcome-badge")).toHaveTextContent("chat.generationOutcome.interrupted");
    expect(screen.queryByTestId("message-finish-notice")).not.toBeInTheDocument();
  });

  it("shows no badge for a completed answer", () => {
    renderItem(assistantMessage(FINISH_REASON.STOP, "answer"));

    expect(screen.queryByTestId("generation-outcome-badge")).not.toBeInTheDocument();
  });
});

describe("ChatMessageItem finish notice with structured output", () => {
  const continueName = "chat.finishNotice.continue";
  const reasonPrefix = "chat.parameters.generation.structuredOutput.continueUnavailable";

  it("disables continue with a reason for a message generated with a JSON response_format", () => {
    const message = createTestMessage({
      id: "msg-structured",
      role: "assistant",
      text: "{",
      generation_result: { finish_reason: FINISH_REASON.LENGTH },
      generation_request: { chat_params: { response_format: { type: "json_object" } } },
    });
    renderItem(message);

    const button = screen.getByRole("button", { name: continueName });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", `${reasonPrefix}.message`);
  });

  it("keeps continue enabled for a message generated with a text response_format", () => {
    const message = createTestMessage({
      id: "msg-text",
      role: "assistant",
      text: "partial",
      generation_result: { finish_reason: FINISH_REASON.LENGTH },
      generation_request: { chat_params: { response_format: { type: "text" } } },
    });
    renderItem(message);

    expect(screen.getByRole("button", { name: continueName })).toBeEnabled();
  });

  it("disables continue on a normal message while the composer selects a JSON format", () => {
    const message = assistantMessage(FINISH_REASON.LENGTH, "partial");
    const defaults = baseProps(message);
    render(
      <ComposerStructuredOutputProvider active>
        <ChatMessageItem {...toChatMessageItemProps(defaults, {})} />
      </ComposerStructuredOutputProvider>,
    );

    const button = screen.getByRole("button", { name: continueName });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", `${reasonPrefix}.composer`);
  });
});
