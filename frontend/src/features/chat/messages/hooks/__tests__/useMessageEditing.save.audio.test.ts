import { act, renderHook } from "@testing-library/react";
import type { Mock } from "vitest";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getAudioPartIdentity } from "@/features/chat/messages/editing";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildMediaAssetId, buildMessageId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import { trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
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

describe("useMessageEditing - Save Operations - mixed attachments", () => {
  let mockOnEditMessage: Mock;

  beforeEach(() => {
    mockOnEditMessage = vi.fn().mockResolvedValue({ status: "saved", messageId: buildMessageId("edited-id") });
  });

  it("saves a message with mixed image, audio, and text attachments as independently retained parts", async () => {
    const imagePart: RenderableImagePart = {
      id: buildPartId("part-image"),
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("image-asset"),
    };
    const audioPart: RenderableInputAudioPart = {
      id: buildPartId("part-audio"),
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset"),
      format: "mp3",
    };
    const textAttachmentPart: TextAttachmentPart = {
      id: buildPartId("part-text-attachment"),
      type: "text_attachment",
      filename: trustedTextAttachmentFilename("notes.md"),
      text: "attached text",
    };
    const mixedMessage = createMockMessage({
      parts: [{ type: "text", text: "Original content" }, imagePart, audioPart, textAttachmentPart],
    });
    const { result } = renderHook(() =>
      useMessageEditing({ messages: [mixedMessage], onEditMessage: mockOnEditMessage }),
    );

    act(() => {
      result.current.actions.startEdit(mixedMessage);
    });

    // Removing only the audio attachment must leave the image and text
    // attachment retained, proving each attachment kind is tracked
    // independently rather than as a single combined attachment state.
    act(() => {
      result.current.actions.editAudioAttachments.removeRetained(getAudioPartIdentity(audioPart));
    });

    await act(async () => {
      await result.current.actions.saveEdit();
    });

    expect(mockOnEditMessage).toHaveBeenCalledWith({
      source: mixedMessage,
      textContent: "Original content",
      imageParts: [imagePart],
      audioParts: [],
      textAttachmentParts: [textAttachmentPart],
      attachmentOrder: [
        { key: `source:image:id:${imagePart.id}`, kind: "image" },
        { key: `source:text:id:${textAttachmentPart.id}`, kind: "text" },
      ],
      orderedAttachments: [
        { key: `source:image:id:${imagePart.id}`, kind: "image", part: imagePart },
        { key: `source:text:id:${textAttachmentPart.id}`, kind: "text", part: textAttachmentPart },
      ],
      action: "save",
      boundaryKey: CHAT_BOUNDARY_KEYS.temp,
    });
  });
});
