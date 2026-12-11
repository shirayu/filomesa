import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageEditing } from "../useMessageEditing";

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: { client_image_resize_effective: true }, isLoading: false }),
}));

const message: Message = {
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "Original content" }],
  created_at: "2025-01-01T00:00:00Z",
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
};

describe("useMessageEditing deferred save synchronization", () => {
  it("runs after the edit draft is cleared", async () => {
    const events: string[] = [];
    const onEditMessage = vi.fn().mockResolvedValue({
      status: "saved",
      messageId: buildMessageId("edited-id"),
      afterSave: () => events.push("after-save"),
    });
    const { result } = renderHook(() =>
      useMessageEditing({
        messages: [message],
        onEditMessage,
        interactionContext: { onMessageEditDraftStateChange: (hasDraft) => events.push(`draft:${hasDraft}`) },
      }),
    );

    act(() => {
      result.current.actions.startEdit(message);
      result.current.actions.setEditedContent("Updated content");
    });
    await act(async () => result.current.actions.saveEdit());

    expect(events).toEqual(["draft:false", "after-save"]);
  });
});
