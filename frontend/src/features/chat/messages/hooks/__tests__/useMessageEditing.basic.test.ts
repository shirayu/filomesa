import { act, renderHook, waitFor } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedTextAttachmentFilename, trustedTextAttachmentIdentity } from "@/types/semantic-types.gen";
import { useMessageEditing } from "../useMessageEditing";

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: { client_image_resize_effective: true },
    isLoading: false,
  }),
}));

const createMockMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "Original content" }],
  created_at: "2025-01-01T00:00:00Z",
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  ...overrides,
});

describe("useMessageEditing - Basic Operations", () => {
  let mockOnEditMessage: Mock;
  let messages: Message[];

  beforeEach(() => {
    mockOnEditMessage = vi.fn().mockResolvedValue({ status: "saved", messageId: "edited-id" });
    messages = [createMockMessage()];
  });

  describe("Initial state", () => {
    it("should initialize with no editing message", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.initialTextAttachmentEditorKey).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isSavingEdit).toBe(false);
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
      expect(result.current.state.editTextareaRef.current).toBeNull();
    });
  });

  describe("startEdit", () => {
    it("should set editing message and content", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
      });

      expect(result.current.state.editingMessage).toEqual(message);
      expect(result.current.state.initialTextAttachmentEditorKey).toBeNull();
      expect(result.current.state.editedContent).toBe(extractDisplayText(message));
    });

    it("stores the requested initial text attachment editor key", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const message = createMockMessage();

      act(() => {
        result.current.actions.startEdit(message, {
          textAttachmentIdentity: trustedTextAttachmentIdentity("id:part-1"),
        });
      });

      expect(result.current.state.initialTextAttachmentEditorKey).toBe("id:part-1");
    });

    it("keeps the ordered key aligned when an id-less text attachment is renamed", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const message = createMockMessage({
        parts: [
          { type: "text", text: "Original content" },
          { type: "text_attachment", filename: trustedTextAttachmentFilename("pasted-text.txt"), text: "hello" },
        ],
      });

      act(() => {
        result.current.actions.startEdit(message);
      });
      act(() => {
        result.current.actions.editTextAttachments.editRetained(
          trustedTextAttachmentIdentity("filename:pasted-text.txt"),
          "hello",
          "renamed.txt",
        );
      });

      expect(result.current.state.attachmentOrder).toEqual([{ key: "source:text:filename:renamed.txt", kind: "text" }]);
    });

    it("should focus textarea after state update", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      // Mock textarea element
      const mockTextarea = document.createElement("textarea");
      vi.spyOn(mockTextarea, "focus");
      mockTextarea.value = "Original content";

      // Assign mock to ref
      act(() => {
        Object.assign(result.current.state.editTextareaRef, { current: mockTextarea });
      });

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
      });

      await waitFor(() => {
        expect(mockTextarea.focus).toHaveBeenCalled();
        expect(mockTextarea.selectionStart).toBe(mockTextarea.value.length);
        expect(mockTextarea.selectionEnd).toBe(mockTextarea.value.length);
      });
    });
  });

  describe("setEditedContent", () => {
    it("should update edited content", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
      });

      act(() => {
        result.current.actions.setEditedContent("New content");
      });

      expect(result.current.state.editedContent).toBe("New content");
    });
  });

  describe("setIsDiscardDialogOpen", () => {
    it("should update discard dialog open state", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      act(() => {
        result.current.actions.setIsDiscardDialogOpen(true);
      });

      expect(result.current.state.isDiscardDialogOpen).toBe(true);

      act(() => {
        result.current.actions.setIsDiscardDialogOpen(false);
      });

      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });
  });
});
