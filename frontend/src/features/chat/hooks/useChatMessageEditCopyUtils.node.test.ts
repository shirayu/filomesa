import { describe, expect, it } from "vitest";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildTextAttachmentFilename,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { applySavedCanonicalMessages, buildCopiedDescendantMessages } from "./useChatMessageEditCopyUtils";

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

describe("buildCopiedDescendantMessages", () => {
  it("copies active descendants with remapped parents and fresh attachment IDs", () => {
    const sibling = createMessage({ id: buildMessageId("edited") });
    const sourcePartId = buildPartId("source-part");
    const descendants = [
      createMessage({
        id: buildMessageId("assistant-source"),
        role: "assistant",
        parent_chat_message_id: buildMessageId("message-id"),
        parts: [
          { id: sourcePartId, type: "text", text: "reply" },
          {
            type: "image",
            id: buildPartId("source-image-part"),
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("shared-asset"),
          },
        ],
        generation_telemetry: {
          part_telemetry: { [sourcePartId]: { source: "assistant" } },
        },
      }),
      createMessage({
        id: buildMessageId("user-source"),
        role: "user",
        parent_chat_message_id: buildMessageId("assistant-source"),
        edited_source_message_id: buildMessageId("older-source"),
        continuation_source_message_id: buildMessageId("older-continuation"),
        parts: [{ type: "text", text: "follow-up" }],
      }),
    ];

    const copied = buildCopiedDescendantMessages(
      sibling,
      descendants,
      new Set([buildMessageId("message-id"), buildMessageId("assistant-source"), buildMessageId("user-source")]),
      {
        createMessageId: (() => {
          const ids = [buildMessageId("copied-assistant"), buildMessageId("copied-user")];
          return () => ids.shift()!;
        })(),
        createPartId: (() => {
          const ids = [buildPartId("copied-text"), buildPartId("copied-image")];
          return () => ids.shift()!;
        })(),
      },
    );

    expect(copied).toHaveLength(2);
    expect(copied[0]).toMatchObject({
      id: buildMessageId("copied-assistant"),
      parent_chat_message_id: buildMessageId("edited"),
      edited_source_message_id: null,
      continuation_source_message_id: null,
    });
    expect(copied[1]).toMatchObject({
      id: buildMessageId("copied-user"),
      parent_chat_message_id: buildMessageId("copied-assistant"),
      edited_source_message_id: null,
      continuation_source_message_id: null,
    });
    expect(copied[0]?.parts[1]).toMatchObject({
      id: buildPartId("copied-image"),
      media_asset_id: buildMediaAssetId("shared-asset"),
    });
    expect(copied[0]?.generation_telemetry?.part_telemetry).toEqual({
      [buildPartId("copied-text")]: { source: "assistant" },
    });
  });

  it("remaps attachment telemetry for every copied attachment kind", () => {
    const textPartId = buildPartId("source-text");
    const imagePartId = buildPartId("source-image");
    const audioPartId = buildPartId("source-audio");
    const textAttachmentPartId = buildPartId("source-text-attachment");
    const outputAudioPartId = buildPartId("source-output-audio");
    const descendant = createMessage({
      id: buildMessageId("source-child"),
      role: "assistant",
      parts: [
        { id: textPartId, type: "text", text: "answer" },
        {
          id: imagePartId,
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("image"),
        },
        {
          id: audioPartId,
          type: "input_audio",
          media_type: "audio/mpeg",
          media_asset_id: buildMediaAssetId("input-audio"),
          format: "mp3",
        },
        {
          id: textAttachmentPartId,
          type: "text_attachment",
          filename: buildTextAttachmentFilename("notes.txt"),
          text: "notes",
        },
        {
          id: outputAudioPartId,
          type: "output_audio",
          media_type: "audio/mpeg",
          media_asset_id: buildMediaAssetId("output-audio"),
          transcript: "answer",
        },
      ],
      generation_telemetry: {
        transition_telemetry: [
          { from_part_id: textPartId, to_part_id: imagePartId, kind: "reasoning_to_answer" },
          { from_part_id: null, to_part_id: audioPartId, kind: "reasoning_to_answer" },
          { from_part_id: buildPartId("missing"), to_part_id: null, kind: "reasoning_to_answer" },
        ],
      },
    });

    const copied = buildCopiedDescendantMessages(
      createMessage({ id: buildMessageId("edited") }),
      [descendant],
      new Set([descendant.id!]),
      {
        createMessageId: () => buildMessageId("copied-child"),
        createPartId: (() => {
          const ids = [
            buildPartId("copied-text"),
            buildPartId("copied-image"),
            buildPartId("copied-input-audio"),
            buildPartId("copied-text-attachment"),
            buildPartId("copied-output-audio"),
          ];
          return () => ids.shift()!;
        })(),
      },
    );

    expect(copied[0]?.parts.map((part) => part.id)).toEqual([
      buildPartId("copied-text"),
      buildPartId("copied-image"),
      buildPartId("copied-input-audio"),
      buildPartId("copied-text-attachment"),
      buildPartId("copied-output-audio"),
    ]);
    expect(copied[0]?.generation_telemetry?.transition_telemetry).toEqual([
      {
        from_part_id: buildPartId("copied-text"),
        to_part_id: buildPartId("copied-image"),
        kind: "reasoning_to_answer",
      },
      {
        from_part_id: null,
        to_part_id: buildPartId("copied-input-audio"),
        kind: "reasoning_to_answer",
      },
      {
        from_part_id: null,
        to_part_id: null,
        kind: "reasoning_to_answer",
      },
    ]);
  });

  it("rejects a generated message ID that collides with reserved tree IDs", () => {
    const sibling = createMessage({ id: buildMessageId("edited") });
    const descendant = createMessage({ id: buildMessageId("source-child") });

    expect(() =>
      buildCopiedDescendantMessages(sibling, [descendant], new Set([buildMessageId("existing")]), {
        createMessageId: () => buildMessageId("existing"),
        createPartId: () => buildPartId("copied-part"),
      }),
    ).toThrow("EDIT_COPY_MESSAGE_ID_COLLISION");
  });

  it("rejects missing source and sibling IDs before copying", () => {
    const descendant = createMessage({ id: buildMessageId("source-child") });

    expect(() =>
      buildCopiedDescendantMessages(createMessage({ id: undefined }), [descendant], new Set(), {
        createMessageId: () => buildMessageId("copied"),
        createPartId: () => buildPartId("part"),
      }),
    ).toThrow("EDIT_COPY_SIBLING_ID_MISSING");

    expect(() =>
      buildCopiedDescendantMessages(
        createMessage({ id: buildMessageId("edited") }),
        [createMessage({ id: undefined })],
        new Set(),
        { createMessageId: () => buildMessageId("copied"), createPartId: () => buildPartId("part") },
      ),
    ).toThrow("EDIT_COPY_SOURCE_ID_MISSING");
  });

  it("rejects a part ID factory that cannot produce a unique ID", () => {
    const descendant = createMessage({
      id: buildMessageId("source-child"),
      parts: [
        { id: buildPartId("source-text"), type: "text", text: "one" },
        {
          id: buildPartId("source-image"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("asset"),
        },
      ],
    });

    expect(() =>
      buildCopiedDescendantMessages(createMessage({ id: buildMessageId("edited") }), [descendant], new Set(), {
        createMessageId: () => buildMessageId("copied"),
        createPartId: () => buildPartId("same-part"),
      }),
    ).toThrow("EDIT_COPY_PART_ID_COLLISION");
  });

  it("applies canonical descendants after the backend remaps each copied parent ID", () => {
    const sibling = createMessage({
      id: buildMessageId("edited"),
      created_at: "2026-02-20T00:00:01.123Z",
      parts: [{ type: "text", text: "edited" }],
    });
    const copied = buildCopiedDescendantMessages(
      sibling,
      [
        createMessage({
          id: buildMessageId("source-child"),
          role: "assistant",
          parent_chat_message_id: buildMessageId("message-id"),
          parts: [{ type: "text", text: "reply" }],
        }),
        createMessage({
          id: buildMessageId("source-follow-up"),
          parent_chat_message_id: buildMessageId("source-child"),
          parts: [{ type: "text", text: "follow-up" }],
        }),
      ],
      new Set([buildMessageId("message-id"), buildMessageId("source-child"), buildMessageId("source-follow-up")]),
      {
        createMessageId: (() => {
          const ids = [buildMessageId("copied-child"), buildMessageId("copied-follow-up")];
          return () => ids.shift()!;
        })(),
        createPartId: () => buildPartId("copied-part"),
      },
    );
    const canonicalSibling = {
      ...sibling,
      id: buildMessageId("canonical-edited"),
      created_at: "2026-02-20T00:00:01.123000Z",
    };
    const canonicalChild = {
      ...copied[0]!,
      id: buildMessageId("canonical-child"),
      parent_chat_message_id: canonicalSibling.id,
    };
    const canonicalFollowUp = {
      ...copied[1]!,
      id: buildMessageId("canonical-follow-up"),
      parent_chat_message_id: canonicalChild.id,
    };
    const applied: Array<[string, string]> = [];

    const result = applySavedCanonicalMessages(
      [sibling, ...copied],
      [canonicalSibling, canonicalChild, canonicalFollowUp],
      new Set([buildMessageId("message-id"), buildMessageId("source-child"), buildMessageId("source-follow-up")]),
      (optimisticId, message) => applied.push([optimisticId, message.id]),
    );

    expect(result?.map((message) => message.id)).toEqual([
      canonicalSibling.id,
      canonicalChild.id,
      canonicalFollowUp.id,
    ]);
    expect(applied).toEqual([
      [sibling.id, canonicalSibling.id],
      [copied[0]!.id, canonicalChild.id],
      [copied[1]!.id, canonicalFollowUp.id],
    ]);
  });

  it.each<{ name: string; savedMessages: Message[] }>([
    {
      name: "missing requested message",
      savedMessages: [],
    },
    {
      name: "duplicate canonical ID",
      savedMessages: [
        { ...createMessage({ id: buildMessageId("canonical") }), id: buildMessageId("canonical") },
        { ...createMessage({ id: buildMessageId("canonical") }), id: buildMessageId("canonical") },
      ],
    },
  ])("rejects an invalid canonical response: $name", ({ savedMessages }) => {
    const requested = createMessage({ id: buildMessageId("optimistic"), parts: [{ type: "text", text: "edited" }] });
    const applied: Array<[string, string]> = [];

    const result = applySavedCanonicalMessages(
      [requested],
      savedMessages,
      new Set([buildMessageId("known")]),
      (optimisticId, message) => applied.push([optimisticId, message.id]),
    );

    expect(result).toBeNull();
    expect(applied).toEqual([]);
  });

  it("rejects canonical responses with an unexpected ID or a broken copied parent chain", () => {
    const sibling = createMessage({
      id: buildMessageId("optimistic-sibling"),
      parts: [{ type: "text", text: "edited" }],
    });
    const child = createMessage({
      id: buildMessageId("optimistic-child"),
      role: "assistant",
      parent_chat_message_id: sibling.id,
      parts: [{ type: "text", text: "reply" }],
    });
    const known = new Set([buildMessageId("known")]);
    const applyCanonicalMessage = () => undefined;

    expect(
      applySavedCanonicalMessages(
        [sibling],
        [
          { ...sibling, id: buildMessageId("canonical-sibling") },
          {
            ...sibling,
            id: buildMessageId("unexpected"),
            parts: [{ type: "text", text: "unexpected" }],
          },
        ],
        known,
        applyCanonicalMessage,
      ),
    ).toBeNull();

    expect(
      applySavedCanonicalMessages(
        [sibling, child],
        [
          { ...sibling, id: buildMessageId("canonical-sibling") },
          { ...child, id: buildMessageId("canonical-child"), parent_chat_message_id: buildMessageId("wrong-parent") },
        ],
        known,
        applyCanonicalMessage,
      ),
    ).toBeNull();
  });

  it("does not apply a batch when the save response omits saved_messages", () => {
    const requested = createMessage({ id: buildMessageId("optimistic") });
    const applyCanonicalMessage = () => undefined;

    expect(applySavedCanonicalMessages([requested], undefined, new Set(), applyCanonicalMessage)).toBeNull();
  });
});
