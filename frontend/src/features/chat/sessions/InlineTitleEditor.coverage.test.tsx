import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import type { ModelCapabilities } from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { InlineTitleEditor } from "./InlineTitleEditor";

const mockMutate = vi.fn();
const mockGenerateMultipleTitles = vi.fn();
const mockHandleError = vi.fn();
const mockHandleSuccess = vi.fn();

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({
    mutate: mockMutate,
    isPending: false,
  }),
  useDeleteChatSession: () => ({
    mutate: vi.fn(),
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
  DeleteSessionDialog: () => null,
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
  selectedModel?: string | null;
  modelCapabilities?: ModelCapabilities;
  isTempMode?: boolean;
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
      selectedModel: props.selectedModel === null ? null : trustedWireModelId(props.selectedModel ?? "test-model"),
      modelCapabilities: props.modelCapabilities,
      isTempMode: props.isTempMode,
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

describe("InlineTitleEditor - branch coverage", () => {
  const mockSessionId = buildSessionId("test-session-id");
  const mockCurrentTitle = "Test Session Title";
  const mockFallbackTitle = "2024-01-01 12:00:00";

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not show delete button in temp mode", () => {
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
        isTempMode={true}
      />,
    );

    expect(screen.queryByTitle("Delete session")).not.toBeInTheDocument();
  });

  it("calls onTitleChange instead of updateTitle in temp mode", async () => {
    const mockOnTitleChange = vi.fn();
    const user = userEvent.setup();

    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
        isTempMode={true}
        onTitleChange={mockOnTitleChange}
      />,
    );

    await user.click(screen.getByTitle("Edit title"));
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "Temp Title");
    await user.click(screen.getAllByRole("button")[0]);

    expect(mockOnTitleChange).toHaveBeenCalledWith("Temp Title");
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("does not call updateTitle when title is only whitespace", async () => {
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

    await user.click(screen.getByTitle("Edit title"));
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "   ");
    await user.click(screen.getAllByRole("button")[0]);

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("calls handleError when save fails", async () => {
    const mockError = new Error("update failed");
    mockMutate.mockImplementation((_: unknown, options: { onError: (e: Error) => void }) => {
      options.onError(mockError);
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

    await user.click(screen.getByTitle("Edit title"));
    const input = screen.getByDisplayValue(mockCurrentTitle);
    await user.clear(input);
    await user.type(input, "New Title");
    await user.click(screen.getAllByRole("button")[0]);

    expect(mockHandleError).toHaveBeenCalledWith(mockError, expect.any(String));
  });

  it("shows title selection popover when titles already exist", async () => {
    mockGenerateMultipleTitles.mockImplementation((_: unknown, options: { onSuccess: (titles: string[]) => void }) => {
      options.onSuccess(["Title A", "Title B"]);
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

    const generateButton = screen.getByTitle("Generate title options");
    await user.click(generateButton);

    expect(screen.getByTestId("title-selection-popover")).toBeInTheDocument();
    await user.click(screen.getByText("Close"));

    mockGenerateMultipleTitles.mockClear();
    await user.click(generateButton);

    expect(mockGenerateMultipleTitles).not.toHaveBeenCalled();
    expect(screen.getByTestId("title-selection-popover")).toBeInTheDocument();
  });

  it("reports a reason-specific message for a recognized client coded generation failure via the caller-owned onError callback", async () => {
    const mockError = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_NO_VALID_CANDIDATES);
    mockGenerateMultipleTitles.mockImplementation((_: unknown, options: { onError: (e: Error) => void }) => {
      options.onError(mockError);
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

    await user.click(screen.getByTitle("Generate title options"));

    expect(mockHandleError).toHaveBeenCalledWith(
      mockError,
      "Failed to generate title",
      "chat-title-generate-multiple",
      "client-coded",
    );
  });

  it("reports a reason-specific message for a recognized client coded regeneration failure via the caller-owned onError callback", async () => {
    const mockError = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE);
    mockGenerateMultipleTitles
      .mockImplementationOnce((_: unknown, options: { onSuccess: (titles: string[]) => void }) => {
        options.onSuccess(["Title A"]);
      })
      .mockImplementationOnce((_: unknown, options: { onError: (e: Error) => void }) => {
        options.onError(mockError);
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

    await user.click(screen.getByTitle("Generate title options"));
    expect(screen.getByTestId("title-selection-popover")).toBeInTheDocument();
    await user.click(screen.getByText("Regenerate"));

    expect(mockHandleError).toHaveBeenCalledWith(
      mockError,
      "Failed to generate title",
      "chat-title-generate-multiple",
      "client-coded",
    );
  });

  it("passes model capabilities to both initial generation and regeneration", async () => {
    const modelCapabilities: ModelCapabilities = {
      image_input: "supported",
      audio_input: "supported",
    };
    mockGenerateMultipleTitles.mockImplementationOnce(
      (_variables: unknown, options: { onSuccess: (titles: string[]) => void }) => {
        options.onSuccess(["Title A"]);
      },
    );

    const user = userEvent.setup();
    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
        modelCapabilities={modelCapabilities}
      />,
    );

    await user.click(screen.getByTitle("Generate title options"));
    await user.click(screen.getByText("Regenerate"));

    expect(mockGenerateMultipleTitles).toHaveBeenNthCalledWith(
      1,
      expect.objectContaining({ modelCapabilities }),
      expect.anything(),
    );
    expect(mockGenerateMultipleTitles).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({ modelCapabilities }),
      expect.anything(),
    );
  });

  it("does not request title generation when no model is selected", async () => {
    const user = userEvent.setup();

    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel={null}
      />,
    );

    await user.click(screen.getByTitle("Generate title options"));

    expect(mockGenerateMultipleTitles).not.toHaveBeenCalled();
  });

  it("calls onTitleChange when title is selected in temp mode", async () => {
    const mockOnTitleChange = vi.fn();
    mockGenerateMultipleTitles.mockImplementation((_: unknown, options: { onSuccess: (titles: string[]) => void }) => {
      options.onSuccess(["Generated Title"]);
    });
    const user = userEvent.setup();

    render(
      <TestInlineTitleEditor
        sessionId={mockSessionId}
        currentTitle={mockCurrentTitle}
        fallbackTitle={mockFallbackTitle}
        canSendMessage={true}
        selectedModel="gpt-3.5-turbo"
        isTempMode={true}
        onTitleChange={mockOnTitleChange}
      />,
    );

    await user.click(screen.getByTitle("Generate title options"));
    expect(screen.getByTestId("title-selection-popover")).toBeInTheDocument();
    await user.click(screen.getByText("Generated Title"));

    expect(mockOnTitleChange).toHaveBeenCalledWith("Generated Title");
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("calls handleError when title selection update fails", async () => {
    mockGenerateMultipleTitles.mockImplementation((_: unknown, options: { onSuccess: (titles: string[]) => void }) => {
      options.onSuccess(["Selected Title"]);
    });
    const mockError = new Error("select failed");
    mockMutate.mockImplementation((_: unknown, options: { onError: (e: Error) => void }) => {
      options.onError(mockError);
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

    await user.click(screen.getByTitle("Generate title options"));
    await user.click(screen.getByText("Selected Title"));

    expect(mockHandleError).toHaveBeenCalledWith(mockError, expect.any(String));
  });

  it("cancels edit when clicking outside the editor", async () => {
    const user = userEvent.setup();

    render(
      <div>
        <TestInlineTitleEditor
          sessionId={mockSessionId}
          currentTitle={mockCurrentTitle}
          fallbackTitle={mockFallbackTitle}
          canSendMessage={true}
          selectedModel="gpt-3.5-turbo"
        />
        <button type="button">Outside</button>
      </div>,
    );

    await user.click(screen.getByTitle("Edit title"));
    expect(screen.getByDisplayValue(mockCurrentTitle)).toBeInTheDocument();

    await user.click(screen.getByText("Outside"));

    expect(screen.queryByDisplayValue(mockCurrentTitle)).not.toBeInTheDocument();
    expect(screen.getByText(mockCurrentTitle)).toBeInTheDocument();
  });
});
