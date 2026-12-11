import { act, renderHook, waitFor } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMediaAssetId, buildMessageId, buildPartId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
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

type EditMessageResult = { status: "saved" | "saved-and-submitted"; messageId: MessageId };

const deferEditMessageResolution = (mockOnEditMessage: Mock): ((result: EditMessageResult) => void) => {
  let resolve: (result: EditMessageResult) => void = () => {};
  mockOnEditMessage.mockImplementation(() => new Promise((r) => (resolve = r)));
  return (result: EditMessageResult) => resolve(result);
};

describe("useMessageEditing - Save Operations", () => {
  let mockOnEditMessage: Mock;
  let mockOnContinue: Mock;
  let mockBeginProjection: Mock;
  let mockClearProjection: Mock;
  let messages: Message[];

  beforeEach(() => {
    mockOnEditMessage = vi.fn().mockResolvedValue({ status: "saved", messageId: buildMessageId("edited-id") });
    mockOnContinue = vi.fn().mockResolvedValue(undefined);
    mockBeginProjection = vi.fn();
    mockClearProjection = vi.fn();
    messages = [createMockMessage()];
  });

  describe("saveEdit", () => {
    it("should save edited message and clear editing state", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        await result.current.actions.saveEdit();
      });

      expect(mockOnEditMessage).toHaveBeenCalledWith({
        source: message,
        textContent: "Updated content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        attachmentOrder: [],
        action: "save",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
      expect(result.current.state.isSavingEdit).toBe(false);
    });

    it("should not save if no message is being edited", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      await act(async () => {
        await result.current.actions.saveEdit();
      });

      expect(mockOnEditMessage).not.toHaveBeenCalled();
    });

    it("should not save if already saving", async () => {
      const resolveEditMessage = deferEditMessageResolution(mockOnEditMessage);
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      let saves: Promise<void>[] = [];
      act(() => {
        saves = [result.current.actions.saveEdit(), result.current.actions.saveEdit()];
      });

      await waitFor(() => expect(result.current.state.isSavingEdit).toBe(true));
      expect(mockOnEditMessage).toHaveBeenCalledTimes(1);

      resolveEditMessage({ status: "saved", messageId: buildMessageId("edited-id") });
      await act(async () => {
        await Promise.all(saves);
      });

      expect(mockOnEditMessage).toHaveBeenCalledTimes(1);
    });

    it("should set isSavingEdit to false even if save fails", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      mockOnEditMessage.mockRejectedValue(new Error("Save failed"));

      const message = createMockMessage();
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        try {
          await result.current.actions.saveEdit();
        } catch {
          // Expected error
        }
      });

      expect(result.current.state.isSavingEdit).toBe(false);
    });
  });

  describe("saveEditAndSubmit", () => {
    it("should save user message and trigger response", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage({ role: "user" });
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).toHaveBeenCalledWith({
        source: message,
        textContent: "Updated content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        attachmentOrder: [],
        action: "save-and-submit",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
    });

    it("should save assistant edits before continuing from the saved sibling", async () => {
      const message = createMockMessage({ role: "assistant" });
      const followUp = createMockMessage({
        id: buildMessageId("msg-2"),
        role: "user",
        parent_chat_message_id: message.id,
      });
      messages = [message, followUp];
      const { result } = renderHook(() =>
        useMessageEditing({
          messages,
          onEditMessage: mockOnEditMessage,
          onContinue: mockOnContinue,
          beginAssistantEditContinuationProjection: mockBeginProjection,
          clearAssistantEditContinuationProjection: mockClearProjection,
        }),
      );

      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).toHaveBeenCalledWith({
        source: message,
        textContent: "Updated content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        attachmentOrder: [],
        action: "save",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
      expect(mockOnContinue).toHaveBeenCalledWith({
        messageId: buildMessageId("edited-id"),
        sourceMessage: expect.objectContaining({
          id: buildMessageId("edited-id"),
          role: "assistant",
          parts: [{ type: "text", text: "Updated content" }],
          edited_source_message_id: message.id,
        }),
        editedContent: undefined,
        deleteSourceAfterContinue: false,
        signal: expect.any(AbortSignal),
        assistantEditContinuationProjectionToken: expect.anything(),
      });
      expect(mockBeginProjection).toHaveBeenCalledWith({
        operationToken: expect.anything(),
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
        sourceMessageId: message.id,
        editedMessageId: buildMessageId("edited-id"),
        carriedMessageIds: [buildMessageId("msg-2")],
      });
      expect(mockClearProjection).toHaveBeenCalledWith(mockBeginProjection.mock.calls[0]?.[0].operationToken);
      expect(result.current.state.editingMessage).toBeNull();
      expect(result.current.state.editedContent).toBe("");
    });

    it("does not continue when assistant attachment order changes", async () => {
      const firstImage = {
        id: buildPartId("assistant-image-1"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("assistant-image-1"),
      };
      const secondImage = {
        id: buildPartId("assistant-image-2"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("assistant-image-2"),
      };
      const message = createMockMessage({
        role: "assistant",
        parts: [{ type: "text", text: "Original content" }, firstImage, secondImage],
      });
      const { result } = renderHook(() =>
        useMessageEditing({
          messages: [message],
          onEditMessage: mockOnEditMessage,
          onContinue: mockOnContinue,
        }),
      );

      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.reorderAttachments!(1, 0);
      });

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).not.toHaveBeenCalled();
      expect(mockOnContinue).not.toHaveBeenCalled();
    });

    it("does not continue assistant edits when saving the edited sibling fails", async () => {
      mockOnEditMessage.mockResolvedValue({ status: "failed", error: new Error("save failed"), retryable: true });
      const { result } = renderHook(() =>
        useMessageEditing({
          messages,
          onEditMessage: mockOnEditMessage,
          onContinue: mockOnContinue,
          beginAssistantEditContinuationProjection: mockBeginProjection,
          clearAssistantEditContinuationProjection: mockClearProjection,
        }),
      );

      const message = createMockMessage({ role: "assistant" });
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).toHaveBeenCalledOnce();
      expect(mockOnContinue).not.toHaveBeenCalled();
      expect(mockBeginProjection).not.toHaveBeenCalled();
      expect(mockClearProjection).toHaveBeenCalledOnce();
      expect(result.current.state.editingMessage).not.toBeNull();
    });

    it("continues after the saved assistant edit replaces the source in the visible branch: assistant-edit-continue-terminal-settled-apply", async () => {
      let resolveSave: ((value: { status: "saved"; messageId: MessageId }) => void) | undefined;
      mockOnEditMessage.mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveSave = resolve;
          }),
      );
      const sourceMessage = createMockMessage({ id: buildMessageId("assistant-source"), role: "assistant" });
      const editedVisibleMessage = createMockMessage({
        id: buildMessageId("assistant-edited"),
        role: "assistant",
        parts: [{ type: "text", text: "Updated content" }],
      });
      const { result, rerender } = renderHook(
        ({ visibleMessages }) =>
          useMessageEditing({
            messages: visibleMessages,
            onEditMessage: mockOnEditMessage,
            onContinue: mockOnContinue,
          }),
        { initialProps: { visibleMessages: [sourceMessage] } },
      );
      act(() => {
        result.current.actions.startEdit(sourceMessage);
        result.current.actions.setEditedContent("Updated content");
      });

      let pending: Promise<void>;
      act(() => {
        pending = result.current.actions.saveEditAndSubmit();
      });
      act(() => {
        rerender({ visibleMessages: [editedVisibleMessage] });
      });

      await act(async () => {
        resolveSave?.({ status: "saved", messageId: buildMessageId("assistant-edited") });
        await pending;
      });

      expect(mockOnContinue).toHaveBeenCalledWith({
        messageId: buildMessageId("assistant-edited"),
        sourceMessage: expect.objectContaining({
          id: buildMessageId("assistant-edited"),
          parts: [{ type: "text", text: "Updated content" }],
        }),
        editedContent: undefined,
        deleteSourceAfterContinue: false,
        signal: expect.any(AbortSignal),
        assistantEditContinuationProjectionToken: expect.anything(),
      });
      expect(mockOnContinue.mock.calls[0]?.[0].signal.aborted).toBe(false);
    });

    it("should mark assistant continuation as saving and prevent concurrent submissions", async () => {
      let resolveContinue: (() => void) | undefined;
      mockOnContinue.mockImplementation(
        () =>
          new Promise<void>((resolve) => {
            resolveContinue = resolve;
          }),
      );
      const { result } = renderHook(() =>
        useMessageEditing({
          messages,
          onEditMessage: mockOnEditMessage,
          onContinue: mockOnContinue,
        }),
      );
      const message = createMockMessage({ role: "assistant" });
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      let firstSubmit: Promise<void>;
      let secondSubmit: Promise<void>;
      act(() => {
        firstSubmit = result.current.actions.saveEditAndSubmit();
        secondSubmit = result.current.actions.saveEditAndSubmit();
      });

      expect(result.current.state.isSavingEdit).toBe(true);
      await waitFor(() => {
        expect(mockOnContinue).toHaveBeenCalledOnce();
      });

      await act(async () => {
        resolveContinue?.();
        await Promise.all([firstSubmit, secondSubmit]);
      });
      expect(result.current.state.isSavingEdit).toBe(false);
    });

    it("aborts an unresolved continuation and ignores its stale completion after a boundary change", async () => {
      let resolveContinue: (() => void) | undefined;
      mockOnContinue.mockImplementation(
        () =>
          new Promise<void>((resolve) => {
            resolveContinue = resolve;
          }),
      );
      const { result, rerender } = renderHook(
        ({ boundaryKey }) =>
          useMessageEditing({
            messages,
            onEditMessage: mockOnEditMessage,
            onContinue: mockOnContinue,
            clearAssistantEditContinuationProjection: mockClearProjection,
            interactionContext: { boundaryKey },
          }),
        { initialProps: { boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")) } },
      );
      const firstMessage = createMockMessage({ role: "assistant" });
      act(() => {
        result.current.actions.startEdit(firstMessage);
      });
      let pending: Promise<void>;
      act(() => {
        pending = result.current.actions.saveEditAndSubmit();
      });
      await waitFor(() => {
        expect(mockOnContinue).toHaveBeenCalledOnce();
      });
      const command = mockOnContinue.mock.calls[0]?.[0];

      act(() => {
        rerender({ boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-2")) });
      });
      expect(command.signal.aborted).toBe(true);
      expect(mockClearProjection).toHaveBeenCalledOnce();

      const secondMessage = createMockMessage({
        role: "assistant",
        parts: [{ type: "text", text: "Second boundary" }],
      });
      act(() => {
        result.current.actions.startEdit(secondMessage);
      });
      await act(async () => {
        resolveContinue?.();
        await pending;
      });

      expect(extractDisplayText(result.current.state.editingMessage!)).toBe("Second boundary");
      expect(result.current.state.isSavingEdit).toBe(false);
    });

    it("should not submit if no message is being edited", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).not.toHaveBeenCalled();
    });

    it("should not submit if message has no id", async () => {
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage({ id: undefined });
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      await act(async () => {
        await result.current.actions.saveEditAndSubmit();
      });

      expect(mockOnEditMessage).not.toHaveBeenCalled();
    });

    it("should not submit if already saving", async () => {
      const resolveEditMessage = deferEditMessageResolution(mockOnEditMessage);
      const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));

      const message = createMockMessage({ role: "user" });
      act(() => {
        result.current.actions.startEdit(message);
        result.current.actions.setEditedContent("Updated content");
      });

      let submits: Promise<void>[] = [];
      act(() => {
        submits = [result.current.actions.saveEditAndSubmit(), result.current.actions.saveEditAndSubmit()];
      });

      await waitFor(() => expect(result.current.state.isSavingEdit).toBe(true));
      expect(mockOnEditMessage).toHaveBeenCalledTimes(1);

      resolveEditMessage({ status: "saved-and-submitted", messageId: buildMessageId("edited-id") });
      await act(async () => {
        await Promise.all(submits);
      });

      expect(mockOnEditMessage).toHaveBeenCalledTimes(1);
    });
  });
});
