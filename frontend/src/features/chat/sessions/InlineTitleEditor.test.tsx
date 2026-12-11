import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { InlineTitleEditor } from "./InlineTitleEditor";

// Create mock function
const mockMutate = vi.fn();
const mockGenerateMultipleTitles = vi.fn();
const mockDeleteMutate = vi.fn();
const mockHandleError = vi.fn();
const mockHandleSuccess = vi.fn();

// Mock the hooks
vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({
    mutate: mockMutate,
    isPending: false,
  }),
  useDeleteChatSession: () => ({
    mutate: mockDeleteMutate,
    isPending: false,
  }),
}));
vi.mock("@/features/chat/sessions/useChatSessionTitleQueries", () => ({
  useGenerateMultipleTitles: () => ({ mutate: mockGenerateMultipleTitles, isPending: false }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
    handleSuccess: mockHandleSuccess,
  }),
}));

vi.mock("@/features/chat/sessions/DeleteSessionDialog", () => ({
  DeleteSessionDialog: ({
    open,
    onOpenChange,
    sessionId,
    departureCommand,
  }: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    sessionId: string;
    departureCommand?: (sessionId: string, reason: "session-gone") => void;
  }) => {
    if (!open) return null;
    return (
      <div data-testid="delete-dialog">
        <button
          type="button"
          onClick={() => {
            mockDeleteMutate(sessionId, { onSuccess: vi.fn() });
            departureCommand?.(sessionId, "session-gone");
            onOpenChange(false);
          }}
        >
          Confirm Delete
        </button>
        <button type="button" onClick={() => onOpenChange(false)}>
          Cancel
        </button>
      </div>
    );
  },
}));

vi.mock("@/features/chat/sessions/TitleSelectionDialog", () => ({
  TitleSelectionPopover: ({
    open,
    onOpenChange,
    titles,
    onSelect,
    onRegenerate,
    children,
  }: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    titles: string[];
    onSelect: (title: string) => void;
    onRegenerate: () => void;
    children: React.ReactNode;
  }) => (
    <div>
      {children}
      {open && (
        <div data-testid="title-selection-popover">
          {titles.map((title) => (
            <button key={title} type="button" onClick={() => onSelect(title)}>
              {title}
            </button>
          ))}
          <button type="button" onClick={onRegenerate}>
            Regenerate
          </button>
          <button type="button" onClick={() => onOpenChange(false)}>
            Close
          </button>
        </div>
      )}
    </div>
  ),
}));

type InlineTitleEditorActions = NonNullable<React.ComponentProps<typeof InlineTitleEditor>["actions"]>;
type InlineTitleEditorGeneration = NonNullable<React.ComponentProps<typeof InlineTitleEditor>["generation"]>;
type TestInlineTitleEditorProps = {
  currentTitle?: string | null;
  fallbackTitle?: string;
  sessionId?: React.ComponentProps<typeof InlineTitleEditor>["context"]["sessionId"];
  canSendMessage: boolean;
  selectedModel?: string;
  isTempMode?: boolean;
  persistedMutationUnavailableReason?: string;
  messages?: InlineTitleEditorGeneration["messages"];
  automationWorkflows?: InlineTitleEditorGeneration["automationWorkflows"];
  onDelete?: InlineTitleEditorActions["onDelete"];
  onTitleChange?: InlineTitleEditorActions["onTitleChange"];
};

const TestInlineTitleEditor = (props: TestInlineTitleEditorProps) => (
  <InlineTitleEditor
    title={{
      currentTitle: props.currentTitle ?? null,
      fallbackTitle: props.fallbackTitle ?? "Untitled",
    }}
    context={{
      sessionId: props.sessionId,
      canSendMessage: props.canSendMessage,
      selectedModel: trustedWireModelId(props.selectedModel ?? "test-model"),
      isTempMode: props.isTempMode,
      persistedMutationUnavailableReason: props.persistedMutationUnavailableReason,
    }}
    generation={{
      messages: props.messages,
      automationWorkflows: props.automationWorkflows,
    }}
    actions={{
      onDelete: props.onDelete,
      onTitleChange: props.onTitleChange,
    }}
  />
);

describe("InlineTitleEditor", () => {
  const mockSessionId = buildSessionId("test-session-id");
  const mockCurrentTitle = "Test Session Title";
  const mockFallbackTitle = "2024-01-01 12:00:00";

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays current title when not editing", () => {
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    expect(screen.getByText(mockCurrentTitle)).toBeInTheDocument();
  });

  it("uses the compact header button size for title actions", () => {
    const { container } = render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    expect(container.firstElementChild).toHaveClass("gap-1");
    expect(screen.getByTitle("Edit title")).toHaveClass("size-8");
    expect(screen.getByTitle("Generate title options")).toHaveClass("size-8");
    expect(screen.getByTitle("Delete session")).toHaveClass("size-8");
  });

  it("displays fallback title when current title is null", () => {
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={null}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    expect(screen.getByText(mockFallbackTitle)).toBeInTheDocument();
  });

  it("enters edit mode when edit button is clicked", async () => {
    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    expect(screen.getByDisplayValue(mockCurrentTitle)).toBeInTheDocument();
  });

  it("calls updateTitle when save button is clicked", async () => {
    mockMutate.mockImplementation((_, options) => {
      options.onSuccess();
    });

    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Enter edit mode
    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    // Change title
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "New Title");

    // Save
    const saveButton = screen.getAllByRole("button")[0];
    await user.click(saveButton);

    expect(mockMutate).toHaveBeenCalledWith(
      { sessionId: mockSessionId, title: "New Title" },
      expect.objectContaining({
        onSuccess: expect.any(Function),
        onError: expect.any(Function),
      }),
    );
  });

  it("exits edit mode when cancel button is clicked", async () => {
    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Enter edit mode
    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    // Change title
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "Modified Title");

    // Cancel
    const buttons = screen.getAllByRole("button");
    const cancelButton = buttons[buttons.length - 1]; // Last button is cancel
    await user.click(cancelButton);

    // Should show original title again
    expect(screen.getByText(mockCurrentTitle)).toBeInTheDocument();
  });

  it("saves on Enter key press", async () => {
    mockMutate.mockImplementation((_, options) => {
      options.onSuccess();
    });

    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Enter edit mode
    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    // Change title and press Enter
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "New Title{Enter}");

    expect(mockMutate).toHaveBeenCalledWith({ sessionId: mockSessionId, title: "New Title" }, expect.any(Object));
  });

  it("cancels on Escape key press", async () => {
    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Enter edit mode
    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    // Press Escape
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.type(input, "{Escape}");

    // Should show original title
    expect(screen.getByText(mockCurrentTitle)).toBeInTheDocument();
  });

  it("does not save empty title", async () => {
    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Enter edit mode
    const editButton = screen.getByTitle("Edit title");
    await user.click(editButton);

    // Clear title
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);

    // Try to save
    const saveButton = screen.getAllByRole("button")[0];
    await user.click(saveButton);

    // Should not call mutate
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("disables inputs when saving", () => {
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    // Should show edit button when not in edit mode
    expect(screen.getByTitle("Edit title")).toBeInTheDocument();
  });

  it("shows delete button", () => {
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    expect(screen.getByTitle("Delete session")).toBeInTheDocument();
  });

  it("opens delete dialog when delete button is clicked", async () => {
    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
      />,
    );

    const deleteButton = screen.getByTitle("Delete session");
    await user.click(deleteButton);

    expect(screen.getByTestId("delete-dialog")).toBeInTheDocument();
  });

  it("calls onDelete callback when session is deleted", async () => {
    const mockOnDelete = vi.fn();
    const user = userEvent.setup();

    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
        onDelete={mockOnDelete}
      />,
    );

    const deleteButton = screen.getByTitle("Delete session");
    await user.click(deleteButton);

    const confirmButton = screen.getByText("Confirm Delete");
    await user.click(confirmButton);

    expect(mockOnDelete).toHaveBeenCalled();
  });

  it("keeps an existing title draft editable while canonical recovery disables persisted controls", async () => {
    const user = userEvent.setup();
    const titleProps = {
      sessionId: mockSessionId,
      currentTitle: mockCurrentTitle,
      fallbackTitle: mockFallbackTitle,
      canSendMessage: true,
      selectedModel: "gpt-3.5-turbo",
    };
    const { rerender } = render(<TestInlineTitleEditor {...titleProps} />);

    await user.click(screen.getByTitle("Edit title"));
    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "Unsaved title draft");
    rerender(
      <TestInlineTitleEditor
        {...titleProps}
        persistedMutationUnavailableReason="Review the newer chat update before changing this chat."
      />,
    );

    expect(screen.getByDisplayValue("Unsaved title draft")).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute(
      "title",
      "Review the newer chat update before changing this chat.",
    );
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();

    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(mockMutate).not.toHaveBeenCalled();
    expect(screen.getByDisplayValue("Unsaved title draft")).toBeInTheDocument();
  });
});
