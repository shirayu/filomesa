import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { ImagePartResponse, InputAudioPartResponse, TextAttachmentPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import { buildEditedSiblingMessage, buildResentUserMessage } from "./useChatMessageActionsUtils";

// Asset-owned metadata that responses add to image/input-audio parts; unknown for these fixtures.
const NO_ASSET_METADATA = { filename: null, original_size_bytes: null } as const;

const createMessage = (overrides: Partial<Message>): Message => ({
  id: buildMessageId("message-id"),
  role: "user",
  parts: [{ type: "text", text: "content" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
  ...overrides,
});

describe("buildEditedSiblingMessage", () => {
  it("sets edited_source_message_id to the source message id", () => {
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }],
    });
    const imageParts = source.parts?.filter((part): part is ImagePartResponse => part.type === "image") ?? [];
    const edited = buildEditedSiblingMessage(source, "new content", imageParts);
    expect(edited.edited_source_message_id).toBe(buildMessageId("user-1"));
  });

  it("does not carry forward edited_source_message_id from source", () => {
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }],
    });
    const imageParts = source.parts?.filter((part): part is ImagePartResponse => part.type === "image") ?? [];
    const edited = buildEditedSiblingMessage(source, "new content", imageParts);
    expect(edited.id).not.toBe("user-1");
    expect(extractDisplayText(edited)).toBe("new content");
  });

  it("preserves image parts from the source message", () => {
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [
        { type: "text", text: "original" },
        {
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("asset-source"),
          ...NO_ASSET_METADATA,
          display_url: "/display.png",
          full_url: "/full.png",
          download_url: "/download.png",
        } satisfies ImagePartResponse,
      ],
    });
    const imageParts = source.parts?.filter((part): part is ImagePartResponse => part.type === "image") ?? [];
    const edited = buildEditedSiblingMessage(source, "new content", imageParts);
    expect(edited.parts).toEqual([
      { type: "text", text: "new content" },
      {
        type: "image",
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("asset-source"),
        ...NO_ASSET_METADATA,
        display_url: "/display.png",
        full_url: "/full.png",
        download_url: "/download.png",
      },
    ]);
  });

  it("does not carry generation metadata into the edited sibling", () => {
    const source = createMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      edited_source_message_id: buildMessageId("previous-edit-source"),
      parts: [{ id: buildPartId("part-old-text"), type: "text", text: "original" }],
      generation_request: { model: "gpt-4.1" },
      generation_result: { finish_reason: "stop" },
      generation_telemetry: {
        started_at: "2026-02-20T00:00:01Z",
        completed_at: "2026-02-20T00:00:02Z",
        part_telemetry: {
          "part-old-text": {
            source: "assistant",
            generated_started_at: "2026-02-20T00:00:01Z",
            generated_completed_at: "2026-02-20T00:00:02Z",
          },
        },
      },
    });

    const edited = buildEditedSiblingMessage(source, "new content", []);

    expect(edited.edited_source_message_id).toBe(buildMessageId("assistant-1"));
    expect(edited.session_id).toBeNull();
    expect(edited.user_id).toBeNull();
    expect(edited.generation_request).toBeUndefined();
    expect(edited.generation_result).toBeUndefined();
    expect(edited.generation_telemetry).toBeUndefined();
  });

  it("preserves explicitly retained image and text attachment parts", () => {
    const imagePart = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-123"),
      ...NO_ASSET_METADATA,
      display_url: "media/123.png",
      full_url: "media/123.png",
      download_url: "media/123.png",
    } satisfies ImagePartResponse;
    const textAttachmentPart: TextAttachmentPart = {
      type: "text_attachment",
      filename: trustedTextAttachmentFilename("notes.md"),
      text: "attached text",
    };
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }, imagePart, textAttachmentPart],
    });
    const imageParts = source.parts?.filter((part): part is ImagePartResponse => part.type === "image") ?? [];
    const textAttachmentParts =
      source.parts?.filter((part): part is TextAttachmentPart => part.type === "text_attachment") ?? [];

    const edited = buildEditedSiblingMessage(source, "new content", imageParts, textAttachmentParts);

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, imagePart, textAttachmentPart]);
  });

  it("does not carry stale part telemetry when retaining image and text attachment parts", () => {
    const imagePart = {
      id: buildPartId("image-part-old"),
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-1"),
      ...NO_ASSET_METADATA,
      display_url: "/display.png",
      full_url: "/full.png",
      download_url: "/download.png",
    } satisfies ImagePartResponse;
    const textAttachmentPart: TextAttachmentPart = {
      id: buildPartId("attachment-part-old"),
      type: "text_attachment",
      filename: trustedTextAttachmentFilename("notes.md"),
      text: "attached text",
    };
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ id: buildPartId("text-part-old"), type: "text", text: "original" }, imagePart, textAttachmentPart],
      generation_telemetry: {
        part_telemetry: {
          "text-part-old": {
            source: "assistant",
            generated_started_at: "2026-02-20T00:00:01Z",
            generated_completed_at: "2026-02-20T00:00:02Z",
          },
          "image-part-old": {
            source: "assistant",
            generated_started_at: "2026-02-20T00:00:01Z",
            generated_completed_at: "2026-02-20T00:00:02Z",
          },
        },
        transition_telemetry: [
          {
            // non-UUID fixture ids: the edited message must drop this telemetry entirely
            from_part_id: buildPartId("text-part-old"),
            to_part_id: buildPartId("image-part-old"),
            kind: "reasoning_to_answer",
            at: "2026-02-20T00:00:02Z",
          },
        ],
      },
    });

    const edited = buildEditedSiblingMessage(source, "new content", [imagePart], [textAttachmentPart]);

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, imagePart, textAttachmentPart]);
    expect(edited.generation_telemetry).toBeUndefined();
  });

  it("preserves an audio part from the source message (edit-time audio loss regression)", () => {
    const audioPart = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset-source"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/audio.mp3",
      full_url: "/audio.mp3",
      download_url: "/audio.mp3",
    } satisfies InputAudioPartResponse;
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }, audioPart],
    });
    const audioParts =
      source.parts?.filter((part): part is InputAudioPartResponse => part.type === "input_audio") ?? [];

    const edited = buildEditedSiblingMessage(source, "new content", [], [], audioParts);

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, audioPart]);
  });

  it("preserves image, audio, and text attachment parts together", () => {
    const imagePart = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-mixed"),
      ...NO_ASSET_METADATA,
      display_url: "/display.png",
      full_url: "/full.png",
      download_url: "/download.png",
    } satisfies ImagePartResponse;
    const audioPart = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset-mixed"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/audio.mp3",
      full_url: "/audio.mp3",
      download_url: "/audio.mp3",
    } satisfies InputAudioPartResponse;
    const textAttachmentPart: TextAttachmentPart = {
      type: "text_attachment",
      filename: trustedTextAttachmentFilename("notes.md"),
      text: "attached text",
    };
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }, imagePart, audioPart, textAttachmentPart],
    });

    const edited = buildEditedSiblingMessage(source, "new content", [imagePart], [textAttachmentPart], [audioPart]);

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, imagePart, audioPart, textAttachmentPart]);
  });

  it("appends newly added mixed attachments in edit selection order", () => {
    const retainedImage = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("retained-image"),
      ...NO_ASSET_METADATA,
      display_url: "/retained.png",
      full_url: "/retained.png",
      download_url: "/retained.png",
    } satisfies ImagePartResponse;
    const addedAudio = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("added-audio"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/added.mp3",
      full_url: "/added.mp3",
      download_url: "/added.mp3",
    } satisfies InputAudioPartResponse;
    const addedText = {
      type: "text_attachment",
      id: buildPartId("added-text"),
      filename: trustedTextAttachmentFilename("added.txt"),
      text: "added",
    } satisfies TextAttachmentPart;
    const source = createMessage({
      parts: [{ type: "text", text: "original" }, retainedImage],
    });

    const edited = buildEditedSiblingMessage(
      source,
      "new content",
      [retainedImage],
      [addedText],
      [addedAudio],
      [
        { key: `source:image:media_asset_id:${retainedImage.media_asset_id}`, kind: "image" },
        { key: "pending:text:added-text-client", kind: "text" },
        { key: "pending:audio:added-audio-client", kind: "audio" },
      ],
      [
        {
          key: `source:image:media_asset_id:${retainedImage.media_asset_id}`,
          kind: "image",
          part: retainedImage,
        },
        { key: "pending:text:added-text-client", kind: "text", part: addedText },
        { key: "pending:audio:added-audio-client", kind: "audio", part: addedAudio },
      ],
    );

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, retainedImage, addedText, addedAudio]);
  });

  it("preserves remaining pending order after an earlier mixed attachment is removed", () => {
    const addedImage = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("added-image-after-remove"),
      ...NO_ASSET_METADATA,
      display_url: "/added-after-remove.png",
      full_url: "/added-after-remove.png",
      download_url: "/added-after-remove.png",
    } satisfies ImagePartResponse;
    const addedAudio = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("added-audio-before-image"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/added-before-image.mp3",
      full_url: "/added-before-image.mp3",
      download_url: "/added-before-image.mp3",
    } satisfies InputAudioPartResponse;
    const source = createMessage({ parts: [{ type: "text", text: "original" }] });

    const edited = buildEditedSiblingMessage(
      source,
      "new content",
      [addedImage],
      [],
      [addedAudio],
      [
        { key: "pending:audio:audio-after-remove", kind: "audio" },
        { key: "pending:image:image-after-remove", kind: "image" },
      ],
      [
        { key: "pending:audio:audio-after-remove", kind: "audio", part: addedAudio },
        { key: "pending:image:image-after-remove", kind: "image", part: addedImage },
      ],
    );

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, addedAudio, addedImage]);
  });

  it("resolves same-kind additions by their stable edit keys", () => {
    const imageA = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("added-image-a"),
      ...NO_ASSET_METADATA,
      display_url: "/added-a.png",
      full_url: "/added-a.png",
      download_url: "/added-a.png",
    } satisfies ImagePartResponse;
    const imageB = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("added-image-b"),
      ...NO_ASSET_METADATA,
      display_url: "/added-b.png",
      full_url: "/added-b.png",
      download_url: "/added-b.png",
    } satisfies ImagePartResponse;
    const source = createMessage({ parts: [{ type: "text", text: "original" }] });

    const edited = buildEditedSiblingMessage(
      source,
      "new content",
      [imageA, imageB],
      [],
      [],
      [
        { key: "pending:image:image-b", kind: "image" },
        { key: "pending:image:image-a", kind: "image" },
      ],
      [
        { key: "pending:image:image-b", kind: "image", part: imageB },
        { key: "pending:image:image-a", kind: "image", part: imageA },
      ],
    );

    expect(edited.parts).toEqual([{ type: "text", text: "new content" }, imageB, imageA]);
  });
});

describe("buildResentUserMessage", () => {
  it("keeps the persisted mixed attachment subsequence order during resend", () => {
    const audioPart = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-first"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/audio.mp3",
      full_url: "/audio.mp3",
      download_url: "/audio.mp3",
    } satisfies InputAudioPartResponse;
    const imagePart = {
      type: "image",
      media_type: "image/avif",
      media_asset_id: buildMediaAssetId("image-second"),
      ...NO_ASSET_METADATA,
      display_url: "/image.avif",
      full_url: "/image.avif",
      download_url: "/image.avif",
    } satisfies ImagePartResponse;
    const textAttachmentPart = {
      type: "text_attachment",
      id: buildPartId("text-third"),
      filename: trustedTextAttachmentFilename("notes.txt"),
      text: "third",
    } satisfies TextAttachmentPart;
    const source = createMessage({
      id: buildMessageId("user-mixed-order"),
      parts: [{ type: "text", text: "original" }, audioPart, imagePart, textAttachmentPart],
    });

    expect(buildResentUserMessage(source).parts).toEqual([
      { type: "text", text: "original" },
      audioPart,
      imagePart,
      textAttachmentPart,
    ]);
  });

  it("preserves image parts and text from targetMessage", () => {
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [
        { type: "text", text: "original" },
        {
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("asset-resent"),
          ...NO_ASSET_METADATA,
          display_url: "/display.png",
          full_url: "/full.png",
          download_url: "/download.png",
        } satisfies ImagePartResponse,
      ],
    });
    const resent = buildResentUserMessage(source);
    expect(resent.parts).toEqual([
      { type: "text", text: "original" },
      {
        type: "image",
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("asset-resent"),
        ...NO_ASSET_METADATA,
        display_url: "/display.png",
        full_url: "/full.png",
        download_url: "/download.png",
      },
    ]);
    expect(extractDisplayText(resent)).toBe("original");
    expect(resent.id).not.toBe("user-1");
    expect(resent.session_id).toBeNull();
    expect(resent.user_id).toBeNull();
    expect(resent.generation_request).toBeUndefined();
    expect(resent.generation_result).toBeUndefined();
    expect(resent.generation_telemetry).toBeUndefined();
  });

  it("preserves an audio part from targetMessage (resend-time audio loss regression)", () => {
    const audioPart = {
      type: "input_audio",
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset-resent"),
      format: "mp3",
      ...NO_ASSET_METADATA,
      display_url: "/audio.mp3",
      full_url: "/audio.mp3",
      download_url: "/audio.mp3",
    } satisfies InputAudioPartResponse;
    const source = createMessage({
      id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "original" }, audioPart],
    });

    const resent = buildResentUserMessage(source);

    expect(resent.parts).toEqual([{ type: "text", text: "original" }, audioPart]);
  });
});
