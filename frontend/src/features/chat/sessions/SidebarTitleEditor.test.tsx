import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { fireEvent, render, screen } from "@/test/utils/test-utils";
import type { SessionId } from "@/types/semantic-types.gen";
import { SidebarTitleEditor } from "./SidebarTitleEditor";

const mockMutate = vi.fn();
let mockIsPending = false;
const mockHandleSuccess = vi.fn();
const mockHandleError = vi.fn();

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({
    mutate: mockMutate,
    get isPending() {
      return mockIsPending;
    },
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
    handleSuccess: mockHandleSuccess,
  }),
}));

const renderEditor = (
  props?: Partial<{
    sessionId: SessionId;
    currentTitle: string | null;
    onFinish: () => void;
    persistedMutationUnavailableReason: string;
  }>,
) => {
  const onFinish = props?.onFinish ?? vi.fn();

  render(
    <SidebarTitleEditor
      sessionId={props?.sessionId ?? buildSessionId("session-1")}
      currentTitle={props?.currentTitle ?? "Original Title"}
      onFinish={onFinish}
      persistedMutationUnavailableReason={props?.persistedMutationUnavailableReason}
    />,
  );

  return { onFinish };
};

describe("SidebarTitleEditor", () => {
  beforeEach(() => {
    mockMutate.mockReset();
    mockHandleSuccess.mockReset();
    mockHandleError.mockReset();
    mockIsPending = false;
  });

  it("saves trimmed titles and notifies success", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation((_variables, options) => {
      options?.onSuccess?.();
    });
    const { onFinish } = renderEditor();

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "  Updated Title  ");

    await user.click(screen.getByTitle("Save"));

    expect(mockMutate).toHaveBeenCalledWith(
      { sessionId: buildSessionId("session-1"), title: "Updated Title" },
      expect.objectContaining({
        onSuccess: expect.any(Function),
        onError: expect.any(Function),
      }),
    );
    expect(mockHandleSuccess).toHaveBeenCalledWith("Title updated successfully");
    expect(onFinish).toHaveBeenCalled();
  });

  it("does not call mutation when the title is blank", async () => {
    const user = userEvent.setup();
    renderEditor({ currentTitle: "" });

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "   ");

    const saveButton = screen.getByTitle("Save");
    expect(saveButton).toBeDisabled();
    await user.click(saveButton);

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("cancels editing via button and restores the original value", async () => {
    const user = userEvent.setup();
    const { onFinish } = renderEditor();

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "New Value");

    await user.click(screen.getByTitle("Cancel"));

    expect(input).toHaveValue("Original Title");
    expect(onFinish).toHaveBeenCalled();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("saves with the Enter key and cancels with Escape", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation((_variables, options) => options?.onSuccess?.());
    const { onFinish } = renderEditor();

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "Key Value");
    await user.keyboard("{Enter}");
    expect(mockMutate).toHaveBeenCalled();

    await user.type(input, "Another Value");
    await user.keyboard("{Escape}");

    expect(input).toHaveValue("Original Title");
    expect(onFinish).toHaveBeenCalledTimes(2);
  });

  it("cancels when clicking outside the editor", async () => {
    const user = userEvent.setup();
    const { onFinish } = renderEditor();

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "Outside Click Value");

    fireEvent.mouseDown(document.body);

    expect(input).toHaveValue("Original Title");
    expect(onFinish).toHaveBeenCalled();
  });

  it("disables controls while a mutation is pending", () => {
    mockIsPending = true;
    renderEditor();

    expect(screen.getByRole("textbox")).toBeDisabled();
    expect(screen.getByTitle("Save")).toBeDisabled();
    expect(screen.getByTitle("Cancel")).toBeDisabled();
  });

  it("shows an error toast when the mutation fails", async () => {
    const user = userEvent.setup();
    const error = new Error("update failed");
    mockMutate.mockImplementation((_variables, options) => {
      options?.onError?.(error);
    });
    renderEditor();

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "Failing Title");

    await user.click(screen.getByTitle("Save"));

    expect(mockHandleError).toHaveBeenCalledWith(error, "Failed to update title");
  });

  it("keeps the draft and Cancel available without starting a mutation during canonical recovery", async () => {
    const user = userEvent.setup();
    const { onFinish } = renderEditor({
      persistedMutationUnavailableReason: "Review the newer chat update before changing this chat.",
    });

    const input = screen.getByRole("textbox");
    await user.clear(input);
    await user.type(input, "Preserved draft{Enter}");

    expect(input).toBeEnabled();
    expect(input).toHaveValue("Preserved draft");
    expect(screen.getByTitle("Review the newer chat update before changing this chat.")).toBeDisabled();
    expect(mockMutate).not.toHaveBeenCalled();

    await user.click(screen.getByTitle("Cancel"));
    expect(onFinish).toHaveBeenCalledOnce();
  });
});
