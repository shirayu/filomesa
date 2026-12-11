import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render, screen, waitFor } from "@/test/utils/test-utils";
import { DeleteSessionsDialog } from "./DeleteSessionsDialog";

const mockMutateAsync = vi.fn();
const mockHandleSuccess = vi.fn();
const mockHandleError = vi.fn();

vi.mock("./useChatSessionQueries", () => ({
  useDeleteChatSession: () => ({
    mutateAsync: mockMutateAsync,
    isPending: false,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleSuccess: mockHandleSuccess,
    handleError: mockHandleError,
  }),
}));

describe("DeleteSessionsDialog", () => {
  const sessionIds = [buildSessionId("session-1"), buildSessionId("session-2")];
  const onDeleted = vi.fn();
  const onOpenChange = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockMutateAsync.mockResolvedValue({ success: true });
  });

  it("deletes every selected session and closes after all succeed", async () => {
    const user = userEvent.setup();
    render(<DeleteSessionsDialog open onOpenChange={onOpenChange} sessionIds={sessionIds} onDeleted={onDeleted} />);

    await user.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockMutateAsync).toHaveBeenNthCalledWith(1, sessionIds[0]);
      expect(mockMutateAsync).toHaveBeenNthCalledWith(2, sessionIds[1]);
      expect(mockHandleSuccess).toHaveBeenCalledWith("Selected chat sessions deleted successfully");
      expect(onDeleted).toHaveBeenCalledOnce();
      expect(onOpenChange).toHaveBeenCalledWith(false);
    });
  });

  it("reports an error and keeps the dialog open when a deletion fails", async () => {
    const user = userEvent.setup();
    const error = new Error("delete failed");
    mockMutateAsync.mockRejectedValueOnce(error);
    render(<DeleteSessionsDialog open onOpenChange={onOpenChange} sessionIds={sessionIds} onDeleted={onDeleted} />);

    await user.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockHandleError).toHaveBeenCalledWith(error, "Failed to delete selected chat sessions");
    });
    expect(mockMutateAsync).toHaveBeenCalledTimes(1);
    expect(onDeleted).not.toHaveBeenCalled();
    expect(onOpenChange).not.toHaveBeenCalled();
  });
});
