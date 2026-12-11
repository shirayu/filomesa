import { describe, expect, it } from "vitest";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { ImagePart, InputAudioPart, TextAttachmentPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { trustedByteSize, trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import {
  createMessageEditDraft,
  extractAudioParts,
  getAudioPartIdentity,
  getImagePartIdentity,
  getTextAttachmentPartIdentity,
  haveSameAudioParts,
  haveSameImageParts,
  haveSameTextAttachmentParts,
  isEditedContentValid,
  isMessageEditDraftDirty,
} from "./editDraft";

const image = (id: string | undefined, mediaAssetId: string): ImagePart => ({
  id: id === undefined ? undefined : buildPartId(id),
  type: "image",
  media_type: "image/png",
  media_asset_id: buildMediaAssetId(mediaAssetId),
});

const audio = (id: string | undefined, mediaAssetId: string): InputAudioPart => ({
  id: id === undefined ? undefined : buildPartId(id),
  type: "input_audio",
  media_type: "audio/mpeg",
  media_asset_id: buildMediaAssetId(mediaAssetId),
  format: "mp3",
});

const textAttachment = (id: string | undefined, filename: string): TextAttachmentPart => ({
  id: id === undefined ? undefined : buildPartId(id),
  type: "text_attachment",
  filename: trustedTextAttachmentFilename(filename),
  text: "content",
});

const source = (
  images: ImagePart[] = [],
  textAttachments: TextAttachmentPart[] = [],
  audios: InputAudioPart[] = [],
): Message => ({
  id: buildMessageId("source"),
  role: "user",
  parts: [{ type: "text", text: "text" }, ...images, ...audios, ...textAttachments],
  session_id: buildSessionId("session"),
  user_id: buildUserId("user"),
  parent_chat_message_id: null,
  created_at: "2026-01-01T00:00:00Z",
});

describe("message edit draft", () => {
  it("detects text-only, image-only, combined, and remove-all changes", () => {
    const first = image("first", "a");
    const message = source([first]);
    const draft = createMessageEditDraft(message);

    expect(isMessageEditDraftDirty(message, draft)).toBe(false);
    expect(isMessageEditDraftDirty(message, { ...draft, textContent: "changed" })).toBe(true);
    expect(isMessageEditDraftDirty(message, { ...draft, retainedImageParts: [] })).toBe(true);
    expect(
      isMessageEditDraftDirty(message, {
        ...draft,
        textContent: "changed",
        retainedImageParts: [image("second", "b")],
      }),
    ).toBe(true);
  });

  it("preserves order and checks media_asset_id for identity", () => {
    const first = image(undefined, "a");
    const equivalent = image(undefined, "a");
    const second = image("second", "c");

    expect(getImagePartIdentity(first)).toBe(`media_asset_id:${buildMediaAssetId("a")}`);
    expect(getImagePartIdentity(first)).toBe(getImagePartIdentity(equivalent));
    expect(haveSameImageParts([first, second], [equivalent, second])).toBe(true);
    expect(haveSameImageParts([first, second], [second, equivalent])).toBe(false);
  });

  it("allows image-only content and rejects empty or oversized content", () => {
    expect(isEditedContentValid("", [image("first", "a")])).toBe(true);
    expect(isEditedContentValid("", [])).toBe(false);
    expect(
      isEditedContentValid(
        "text",
        Array.from({ length: 6 }, (_, index) => image(String(index), String(index))),
      ),
    ).toBe(false);
  });

  it("detects text attachment changes (add, remove, retain)", () => {
    const first = textAttachment("first", "a.md");
    const message = source([], [first]);
    const draft = createMessageEditDraft(message);

    expect(isMessageEditDraftDirty(message, draft)).toBe(false);
    expect(isMessageEditDraftDirty(message, { ...draft, retainedTextAttachmentParts: [] })).toBe(true);
    expect(
      isMessageEditDraftDirty(message, {
        ...draft,
        pendingTextFiles: [
          {
            clientId: trustedClientAttachmentId("c1"),
            name: trustedTextAttachmentFilename("b.md"),
            sizeBytes: trustedByteSize(5),
            text: "hi",
          },
        ],
      }),
    ).toBe(true);
  });

  it("preserves order and checks filename for text attachment identity", () => {
    const first = textAttachment(undefined, "a.md");
    const equivalent = textAttachment(undefined, "a.md");
    const second = textAttachment("second", "c.md");

    expect(getTextAttachmentPartIdentity(first)).toBe(getTextAttachmentPartIdentity(equivalent));
    expect(haveSameTextAttachmentParts([first, second], [equivalent, second])).toBe(true);
    expect(haveSameTextAttachmentParts([first, second], [second, equivalent])).toBe(false);
  });

  it("allows text-attachment-only content and rejects when everything is empty", () => {
    expect(isEditedContentValid("", [], [textAttachment("first", "a.md")])).toBe(true);
    expect(isEditedContentValid("", [], [])).toBe(false);
  });

  it("treats a same-identity text attachment with different text as not equal (dirty-check regression)", () => {
    const original = textAttachment("first", "a.md");
    const edited = { ...original, text: "changed content" };

    expect(getTextAttachmentPartIdentity(original)).toBe(getTextAttachmentPartIdentity(edited));
    expect(haveSameTextAttachmentParts([original], [edited])).toBe(false);
  });

  it("marks the draft dirty when a retained attachment's text is edited in place, same identity and filename", () => {
    const first = textAttachment("first", "a.md");
    const message = source([], [first]);
    const draft = createMessageEditDraft(message);

    const editedDraft = {
      ...draft,
      retainedTextAttachmentParts: draft.retainedTextAttachmentParts.map((part) => ({
        ...part,
        text: "edited content",
      })),
    };

    expect(isMessageEditDraftDirty(message, editedDraft)).toBe(true);
  });

  it("does not mark the draft dirty when retained attachment text and identity are both unchanged", () => {
    const first = textAttachment("first", "a.md");
    const message = source([], [first]);
    const draft = createMessageEditDraft(message);

    expect(isMessageEditDraftDirty(message, draft)).toBe(false);
  });

  it("treats a same-identity, same-text text attachment with a different filename as not equal (9.1 filename dirty detection)", () => {
    const original = textAttachment("first", "a.md");
    const renamed = { ...original, filename: trustedTextAttachmentFilename("renamed.md") };

    expect(getTextAttachmentPartIdentity(original)).toBe(getTextAttachmentPartIdentity(renamed));
    expect(haveSameTextAttachmentParts([original], [renamed])).toBe(false);
  });

  it("marks the draft dirty when a retained attachment's filename is edited in place, same identity and text", () => {
    const first = textAttachment("first", "a.md");
    const message = source([], [first]);
    const draft = createMessageEditDraft(message);

    const editedDraft = {
      ...draft,
      retainedTextAttachmentParts: draft.retainedTextAttachmentParts.map((part) => ({
        ...part,
        filename: trustedTextAttachmentFilename("renamed.md"),
      })),
    };

    expect(isMessageEditDraftDirty(message, editedDraft)).toBe(true);
  });

  it("detects audio changes (add, remove, retain) the same way image changes are detected", () => {
    const first = audio("first", "a");
    const message = source([], [], [first]);
    const draft = createMessageEditDraft(message);

    expect(isMessageEditDraftDirty(message, draft)).toBe(false);
    expect(isMessageEditDraftDirty(message, { ...draft, retainedAudioParts: [] })).toBe(true);
    expect(
      isMessageEditDraftDirty(message, {
        ...draft,
        retainedAudioParts: [audio("second", "b")],
      }),
    ).toBe(true);
  });

  it("preserves order and checks media_asset_id for audio identity", () => {
    const first = audio(undefined, "a");
    const equivalent = audio(undefined, "a");
    const second = audio("second", "c");

    expect(getAudioPartIdentity(first)).toBe(`media_asset_id:${buildMediaAssetId("a")}`);
    expect(getAudioPartIdentity(first)).toBe(getAudioPartIdentity(equivalent));
    expect(haveSameAudioParts([first, second], [equivalent, second])).toBe(true);
    expect(haveSameAudioParts([first, second], [second, equivalent])).toBe(false);
  });

  it("extracts only input_audio parts from a message's raw parts", () => {
    const first = audio("first", "a");
    const message = source([image("img", "img-asset")], [textAttachment("txt", "a.md")], [first]);

    expect(extractAudioParts(message)).toEqual([first]);
  });

  it("allows audio-only content and rejects when everything is empty", () => {
    expect(isEditedContentValid("", [], [], [audio("first", "a")])).toBe(true);
    expect(isEditedContentValid("", [], [], [])).toBe(false);
  });

  it("creates a draft that retains the source message's audio parts", () => {
    const first = audio("first", "a");
    const message = source([], [], [first]);

    const draft = createMessageEditDraft(message);

    expect(draft.retainedAudioParts).toEqual([first]);
    expect(draft.pendingAudios).toEqual([]);
  });
});
