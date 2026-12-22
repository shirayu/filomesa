import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import type { ChatTree } from "@/types/chat";
import { type ChatMessageItemFixtureProps, toChatMessageItemProps } from "./__tests__/fixtures/chatMessageItemProps";
import { ChatMessageItem } from "./ChatMessageItem";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("./actions", () => ({ MessageActionBar: () => <div /> }));
vi.mock("./editors", () => ({ InlineMessageEditor: () => <div /> }));
vi.mock("./branch", () => ({ BranchToggle: () => <div /> }));
vi.mock("./details", () => ({ MessageDetails: () => <div /> }));
vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <pre data-testid="markdown">{children}</pre>,
}));
vi.mock("@/lib/datetime", () => ({ useDateTime: () => ({ formatDisplay: (date: string) => date }) }));

const chatTree: ChatTree = { roots: [], nodeMap: new Map() };

const structuredMessage = (text: string, overrides: Partial<Parameters<typeof createTestMessage>[0]> = {}) =>
  createTestMessage({
    id: "msg-structured",
    role: "assistant",
    text,
    generation_request: { chat_params: { response_format: { type: "json_object" } } },
    generation_result: { finish_reason: FINISH_REASON.STOP },
    ...overrides,
  });

const renderItem = (
  message: ReturnType<typeof structuredMessage>,
  overrides: Partial<ChatMessageItemFixtureProps> = {},
) => {
  const defaults = {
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
  };
  return render(<ChatMessageItem {...toChatMessageItemProps(defaults, overrides)} />);
};

describe("ChatMessageItem structured output", () => {
  it("shows formatted JSON in a json fence and switches to the raw text", async () => {
    const user = userEvent.setup();
    renderItem(structuredMessage('{"a":"<b>x</b> **y**"}'));

    expect(screen.getByTestId("markdown").textContent).toBe('```json\n{\n  "a": "<b>x</b> **y**"\n}\n```');

    await user.click(screen.getByTestId("structured-output-toggle"));

    expect(screen.getByTestId("markdown").textContent).toBe('{"a":"<b>x</b> **y**"}');
    expect(screen.getByTestId("structured-output-toggle")).toHaveTextContent("chat.structuredOutput.showFormatted");
  });

  it("shows raw text with a notice when the output is not complete JSON", () => {
    renderItem(structuredMessage('{"a": 1', { generation_result: { finish_reason: FINISH_REASON.LENGTH } }));

    expect(screen.getByTestId("markdown").textContent).toBe('{"a": 1');
    expect(screen.getByTestId("structured-output-unparseable")).toBeInTheDocument();
    expect(screen.queryByTestId("structured-output-toggle")).not.toBeInTheDocument();
  });

  it("shows the unparseable notice for an empty finished structured output", () => {
    renderItem(structuredMessage(""));

    expect(screen.getByTestId("structured-output-unparseable")).toBeInTheDocument();
  });

  it("leaves messages without a structured generation record unchanged", () => {
    renderItem(
      structuredMessage('{"a":1}', { generation_request: { chat_params: { response_format: { type: "text" } } } }),
    );

    expect(screen.getByTestId("markdown").textContent).toBe('{"a":1}');
    expect(screen.queryByTestId("structured-output-toggle")).not.toBeInTheDocument();
    expect(screen.queryByTestId("structured-output-unparseable")).not.toBeInTheDocument();
  });

  it("renders the same for a just-finished message and its reloaded copy", () => {
    const text = '{"a":1}';
    const first = renderItem(structuredMessage(text));
    const firstHtml = first.container.innerHTML;
    first.unmount();
    const reloaded = renderItem(structuredMessage(text, { isStreaming: false }));

    expect(reloaded.container.innerHTML).toBe(firstHtml);
  });

  it("shows a provisional structure while streaming and the raw text on toggle", async () => {
    const user = userEvent.setup();
    renderItem(structuredMessage('{"a":"x","b":[1,', { isStreaming: true }));

    expect(screen.getByTestId("structured-output-provisional")).toBeInTheDocument();
    expect(screen.getByTestId("markdown").textContent).toBe('```json\n{\n  "a": "x",\n  "b": [\n    1\n  ]\n}\n```');
    expect(screen.queryByTestId("structured-output-unparseable")).not.toBeInTheDocument();

    await user.click(screen.getByTestId("structured-output-toggle"));

    expect(screen.getByTestId("markdown").textContent).toBe('{"a":"x","b":[1,');
  });

  it("shows raw streaming text when the stream is not JSON", () => {
    renderItem(structuredMessage("Sure! here", { isStreaming: true }));

    expect(screen.getByTestId("markdown").textContent).toBe("Sure! here");
    expect(screen.queryByTestId("structured-output-provisional")).not.toBeInTheDocument();
  });

  it("drops the provisional structure for a stopped generation", () => {
    renderItem(structuredMessage('{"a":"x', { generation_result: { finish_reason: FINISH_REASON.ABORTED } }));

    expect(screen.getByTestId("markdown").textContent).toBe('{"a":"x');
    expect(screen.getByTestId("structured-output-unparseable")).toBeInTheDocument();
  });
});
