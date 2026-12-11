import { act, renderHook } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageEditing } from "../useMessageEditing";

const createMockMessage = (): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "Original content" }],
  created_at: "2025-01-01T00:00:00Z",
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
});

describe("useMessageEditing - boundary cleanup", () => {
  let mockOnEditMessage: Mock;
  const messages = [createMockMessage()];

  beforeEach(() => {
    mockOnEditMessage = vi.fn().mockResolvedValue({ status: "saved", messageId: "edited-id" });
  });

  const dispatchPointerDown = (target: Element) => {
    target.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, cancelable: true, composed: true }));
  };

  it("uses the editor boundary marker when the production ref is temporarily unavailable", () => {
    const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
    const fieldset = document.createElement("fieldset");
    fieldset.dataset.inlineMessageEditorBoundary = "true";
    const insideButton = document.createElement("button");
    fieldset.append(insideButton);
    document.body.append(fieldset);

    act(() => {
      result.current.actions.startEdit(createMockMessage());
      result.current.actions.registerEditFieldset(null);
    });

    act(() => {
      dispatchPointerDown(insideButton);
    });

    expect(result.current.state.editingMessage).not.toBeNull();
    fieldset.remove();
  });

  it("uses the composed path when the pointer target is not an element", () => {
    const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
    const fieldset = document.createElement("fieldset");
    fieldset.dataset.inlineMessageEditorBoundary = "true";
    const insideButton = document.createElement("button");
    fieldset.append(insideButton);
    document.body.append(fieldset);

    act(() => {
      result.current.actions.startEdit(createMockMessage());
      result.current.actions.registerEditFieldset(null);
    });

    const pointerDown = new PointerEvent("pointerdown", { bubbles: true, cancelable: true, composed: true });
    Object.defineProperty(pointerDown, "composedPath", {
      value: () => [insideButton, fieldset, document, window],
    });

    act(() => {
      document.dispatchEvent(pointerDown);
    });

    expect(result.current.state.editingMessage).not.toBeNull();
    fieldset.remove();
  });

  it("clears menu activity when the editor boundary is detached", () => {
    const { result } = renderHook(() => useMessageEditing({ messages, onEditMessage: mockOnEditMessage }));
    const outsideDiv = document.createElement("div");
    document.body.append(outsideDiv);

    act(() => {
      result.current.actions.startEdit(createMockMessage());
      result.current.actions.setIsAttachMenuOpen(true);
      result.current.actions.registerEditFieldset(null);
    });

    act(() => {
      dispatchPointerDown(outsideDiv);
    });

    expect(result.current.state.editingMessage).toBeNull();
    outsideDiv.remove();
  });
});
