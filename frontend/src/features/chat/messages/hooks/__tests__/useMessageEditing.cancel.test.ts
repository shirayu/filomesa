import { act, renderHook } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMediaAssetId, buildMessageId, buildPartId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageEditing } from "../useMessageEditing";
import type { EditContainerBlurEvent } from "../useMessageEditing.types";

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

const createBlurEvent = (
  relatedTarget: EventTarget | null = null,
  currentTarget: HTMLFieldSetElement = document.createElement("fieldset"),
): EditContainerBlurEvent => ({ currentTarget, relatedTarget });

describe("useMessageEditing - Cancel and Discard", () => {
  let mockOnEditMessage: Mock;
  let messages: Message[];

  beforeEach(() => {
    mockOnEditMessage = vi.fn().mockResolvedValue({ status: "saved", messageId: "edited-id" });
    messages = [createMockMessage()];
  });

  describe("cancelEdit", () => {
    it("should clear editing state if no changes", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
      });

      act(() => {
        result.current.actions.cancelEdit();
      });

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });

    it("clears the ordered attachment state when reordered attachments are cancelled", () => {
      const firstImage = {
        id: buildPartId("cancel-image-1"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("cancel-image-1"),
      };
      const secondImage = {
        id: buildPartId("cancel-image-2"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("cancel-image-2"),
      };
      const message = createMockMessage({
        parts: [{ type: "text", text: "Original content" }, firstImage, secondImage],
      });
      const { result } = renderHook(() => useMessageEditing({ messages: [message], onEditMessage: mockOnEditMessage }));

      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.reorderAttachments!(1, 0);
        result.current.actions.cancelEdit();
      });

      expect(result.current.state.attachmentOrder).toEqual([]);
    });

    it("should open discard dialog if there are unsaved changes", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      act(() => {
        result.current.actions.cancelEdit();
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(true);
    });
  });

  describe("confirmDiscard", () => {
    it("should clear editing state and close dialog", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
        result.current.actions.setIsDiscardDialogOpen(true);
      });

      act(() => {
        result.current.actions.confirmDiscard();
      });

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });
  });

  describe("handleEditContainerBlur", () => {
    it("should open discard dialog if focus moves outside and there are unsaved changes", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      const container = document.createElement("fieldset");
      const outsideTarget = document.createElement("button");
      const mockEvent = createBlurEvent(outsideTarget, container);

      act(() => {
        result.current.actions.handleEditContainerBlur(mockEvent);
      });

      expect(result.current.state.isDiscardDialogOpen).toBe(true);
    });

    it("should clear editing state if focus moves outside and no unsaved changes", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
      });

      const container = document.createElement("fieldset");
      const outsideTarget = document.createElement("button");
      const mockEvent = createBlurEvent(outsideTarget, container);

      act(() => {
        result.current.actions.handleEditContainerBlur(mockEvent);
      });

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });

    it("should not do anything if focus stays within container", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      const container = document.createElement("fieldset");
      const insideTarget = document.createElement("button");
      container.append(insideTarget);
      const mockEvent = createBlurEvent(insideTarget, container);

      act(() => {
        result.current.actions.handleEditContainerBlur(mockEvent);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });

    it("should not open discard dialog when focus moves to a retained editor menu", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setEditedContent("Updated content");
      });

      const container = document.createElement("fieldset");
      const menuTarget = document.createElement("button");
      menuTarget.dataset.inlineMessageEditorInteraction = "retain";

      act(() => {
        result.current.actions.handleEditContainerBlur(createBlurEvent(menuTarget, container));
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });

    it("should not do anything if a null relatedTarget signals a window/tab switch", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setEditedContent("Updated content");
      });

      act(() => {
        result.current.actions.handleEditContainerBlur(createBlurEvent());
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(false);
    });

    it("should not do anything if saving", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      mockOnEditMessage.mockImplementation(() => new Promise((resolve) => setTimeout(() => resolve(null), 100)));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      // Start save
      let savePromise: Promise<void>;
      act(() => {
        savePromise = result.current.actions.saveEdit();
      });

      const mockEvent = createBlurEvent(document.createElement("button"));

      act(() => {
        result.current.actions.handleEditContainerBlur(mockEvent);
      });

      expect(result.current.state.isDiscardDialogOpen).toBe(false);

      await act(async () => {
        await savePromise;
      });
    });
  });

  describe("document capture pointerdown", () => {
    const dispatchPointerDown = (target: Element) => {
      target.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, cancelable: true, composed: true }));
    };

    it("cancels a clean edit for a nonfocusable external pointerdown, mounted or unmounted", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
      });

      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).toBeNull();
      outsideDiv.remove();
    });

    it("opens the discard dialog for an external pointerdown on a dirty edit", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setEditedContent("Updated content");
      });

      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.isDiscardDialogOpen).toBe(true);
      outsideDiv.remove();
    });

    it("is not effective for a pointerdown inside the registered fieldset", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const fieldset = document.createElement("fieldset");
      const insideButton = document.createElement("button");
      fieldset.append(insideButton);
      document.body.append(fieldset);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.registerEditFieldset(fieldset);
      });

      act(() => {
        dispatchPointerDown(insideButton);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      fieldset.remove();
    });

    it("is not effective while an attach menu Portal reports open", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const portalNode = document.createElement("div");
      document.body.append(portalNode);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setIsAttachMenuOpen(true);
      });

      act(() => {
        dispatchPointerDown(portalNode);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      portalNode.remove();
    });

    it("is not effective while the inline text attachment editor reports dirty", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setIsTextAttachmentEditorDirty(true);
      });

      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      outsideDiv.remove();
    });

    it("is not effective while saving", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      mockOnEditMessage.mockImplementation(() => new Promise((resolve) => setTimeout(() => resolve(null), 100)));
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setEditedContent("Updated content");
      });
      let savePromise: Promise<void>;
      act(() => {
        savePromise = result.current.actions.saveEdit();
      });

      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      outsideDiv.remove();

      await act(async () => {
        await savePromise;
      });
    });

    it("is not effective while a modal reports active", () => {
      const { result } = renderHook(() =>
        useMessageEditing({
          messages,
          onEditMessage: mockOnEditMessage,
          interactionContext: { isModalActive: true },
        }),
      );
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
      });

      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).not.toBeNull();
      outsideDiv.remove();
    });

    it("does not register a listener once the edit is cancelled", () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
      const outsideDiv = document.createElement("div");
      document.body.append(outsideDiv);

      act(() => {
        result.current.actions.startEdit(createMockMessage());
      });
      act(() => {
        result.current.actions.cancelEdit();
      });

      // A pointerdown after cancellation must not attempt to cancel again (idempotent, no-op).
      act(() => {
        dispatchPointerDown(outsideDiv);
      });

      expect(result.current.state.editingMessage).toBeNull();
      outsideDiv.remove();
    });
  });

  describe("Cleanup on message removal", () => {
    it("should clear editing state if editing message is removed from list", () => {
      const { result, rerender } = renderHook(
        ({ messages: msgs }) =>
          useMessageEditing({
            messages: msgs,
            onEditMessage: mockOnEditMessage,
          }),
        {
          initialProps: { messages },
        },
      );

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      // Remove message from list
      rerender({ messages: [] });

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isSavingEdit).toBe(false);
    });

    it("should not clear editing state if editing message still exists", () => {
      const { result, rerender } = renderHook(
        ({ messages: msgs }) =>
          useMessageEditing({
            messages: msgs,
            onEditMessage: mockOnEditMessage,
          }),
        {
          initialProps: { messages },
        },
      );

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      // Re-render with same messages
      rerender({ messages: [message] });

      expect(result.current.state.editingMessage).not.toBeNull();
      expect(result.current.state.editedContent).toBe("Updated content");
    });

    it("discards the active edit when the session boundary changes", () => {
      const { result, rerender } = renderHook(
        ({ boundaryKey }) =>
          useMessageEditing({
            messages,
            onEditMessage: mockOnEditMessage,
            interactionContext: { boundaryKey },
          }),
        { initialProps: { boundaryKey: CHAT_BOUNDARY_KEYS.temp } },
      );
      act(() => {
        result.current.actions.startEdit(createMockMessage());
        result.current.actions.setEditedContent("Updated content");
      });

      rerender({ boundaryKey: createSessionChatBoundaryKey(buildSessionId("saved-session")) });

      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isSavingEdit).toBe(false);
    });
  });
});
