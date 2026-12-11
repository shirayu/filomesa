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
import {
  ProviderRequestContentError,
  toProviderRequestPatchMessage,
  toSessionlessChatCompletionMessage,
} from "./providerRequestMessages";

const createMessage = (overrides: Partial<Message> = {}): Message => ({
  id: buildMessageId("message-1"),
  role: "assistant",
  parts: [{ id: buildPartId("part-1"), type: "text", text: "hello" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: buildMessageId("parent-1"),
  created_at: "2026-02-20T00:00:00Z",
  generation_request: { model: "gpt-4.1" },
  generation_result: { finish_reason: "stop" },
  generation_telemetry: {
    part_telemetry: {
      "part-1": {
        source: "assistant",
        generated_started_at: "2026-02-20T00:00:01Z",
        generated_completed_at: "2026-02-20T00:00:02Z",
      },
    },
  },
  isStreaming: false,
  ...overrides,
});

describe("toSessionlessChatCompletionMessage", () => {
  it("collapses a single text part to the historical plain-string content shape", () => {
    const requestMessage = toSessionlessChatCompletionMessage(createMessage());

    expect(requestMessage).toEqual({
      role: "assistant",
      content: "hello",
    });
  });

  it("builds provider content from text attachments and images", () => {
    const requestMessage = toSessionlessChatCompletionMessage(
      createMessage({
        role: "user",
        parts: [
          { type: "text", text: "caption" },
          { type: "text_attachment", filename: buildTextAttachmentFilename("notes.md"), text: "attached" },
          {
            id: buildPartId("image-part"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("media-asset-1"),
            display_url: "/assets/display.png",
            full_url: "/assets/full.png",
            download_url: "/assets/download.png",
          } satisfies Message["parts"][number],
        ],
      }),
    );

    expect(requestMessage).toEqual({
      role: "user",
      content: [
        { type: "text", text: "caption" },
        { type: "text", text: "notes.md:\nattached" },
        { type: "image_url", image_url: { url: buildMediaAssetId("media-asset-1") } },
      ],
    });
  });

  it("converts input audio parts to the backend input_audio content block", () => {
    const requestMessage = toSessionlessChatCompletionMessage(
      createMessage({
        role: "user",
        parts: [
          { type: "text", text: "transcribe this" },
          {
            id: buildPartId("audio-part"),
            type: "input_audio",
            media_asset_id: buildMediaAssetId("audio-asset"),
            media_type: "audio/wav",
            format: "wav",
            display_url: "/audio/display",
            full_url: "/audio/full",
            download_url: "/audio/download",
          },
        ],
      }),
    );

    expect(requestMessage).toEqual({
      role: "user",
      content: [
        { type: "text", text: "transcribe this" },
        { type: "input_audio", input_audio: { data: buildMediaAssetId("audio-asset"), format: "wav" } },
      ],
    });
  });

  it("keeps an attachment-only message with an empty text part valid", () => {
    const requestMessage = toSessionlessChatCompletionMessage(
      createMessage({
        role: "user",
        parts: [
          { type: "text", text: "" },
          {
            id: buildPartId("image-part"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("media-asset-1"),
          },
        ],
      }),
    );

    expect(requestMessage).toEqual({
      role: "user",
      content: [
        { type: "text", text: "" },
        { type: "image_url", image_url: { url: buildMediaAssetId("media-asset-1") } },
      ],
    });
  });

  it("rejects a message whose parts are missing", () => {
    const message = createMessage();
    Reflect.set(message, "parts", undefined);

    expect(() => toSessionlessChatCompletionMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects a message with an empty parts array", () => {
    expect(() => toSessionlessChatCompletionMessage(createMessage({ parts: [] }))).toThrow(ProviderRequestContentError);
  });

  it("rejects a message with only empty text and no media", () => {
    expect(() => toSessionlessChatCompletionMessage(createMessage({ parts: [{ type: "text", text: "" }] }))).toThrow(
      ProviderRequestContentError,
    );
  });

  it("rejects an unsupported content part instead of falling back to empty text", () => {
    const message = createMessage({
      parts: [
        { type: "text", text: "Here is my answer" },
        { id: buildPartId("part-1"), type: "reasoning", thinking: "internal reasoning trace" },
      ],
    });

    expect(() => toSessionlessChatCompletionMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects an unknown future content part type", () => {
    const message = createMessage({
      parts: [{ id: buildPartId("part-1"), type: "future_media", value: "kept" } satisfies Message["parts"][number]],
    });

    expect(() => toSessionlessChatCompletionMessage(message)).toThrow(ProviderRequestContentError);
  });
});

describe("toProviderRequestPatchMessage", () => {
  it("keeps text and text attachment parts for a user message", () => {
    const requestMessage = toProviderRequestPatchMessage(
      createMessage({
        role: "user",
        parts: [
          { type: "text", text: "caption" },
          { type: "text_attachment", filename: buildTextAttachmentFilename("notes.md"), text: "attached" },
        ],
      }),
    );

    expect(requestMessage).toEqual({
      role: "user",
      parts: [
        { type: "text", text: "caption" },
        { type: "text_attachment", filename: buildTextAttachmentFilename("notes.md"), text: "attached" },
      ],
    });
  });

  it("keeps text, text attachment, and reasoning parts for an assistant message", () => {
    const requestMessage = toProviderRequestPatchMessage(
      createMessage({
        role: "assistant",
        parts: [
          { type: "text", text: "hello" },
          { id: buildPartId("reasoning-part"), type: "reasoning", thinking: "chain" },
        ],
      }),
    );

    expect(requestMessage).toEqual({
      role: "assistant",
      parts: [
        { type: "text", text: "hello" },
        { type: "reasoning", thinking: "chain" },
      ],
    });
  });

  it("rejects an image part on a user provider request patch message", () => {
    const message = createMessage({
      role: "user",
      parts: [
        {
          id: buildPartId("image-part"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("media-asset-1"),
        },
      ],
    });

    expect(() => toProviderRequestPatchMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects an image part on an assistant provider request patch message", () => {
    const message = createMessage({
      role: "assistant",
      parts: [
        {
          id: buildPartId("image-part"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("media-asset-1"),
        },
      ],
    });

    expect(() => toProviderRequestPatchMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects an input_audio part on a provider request patch message", () => {
    const message = createMessage({
      role: "user",
      parts: [
        {
          id: buildPartId("audio-part"),
          type: "input_audio",
          media_asset_id: buildMediaAssetId("audio-asset"),
          media_type: "audio/wav",
          format: "wav",
        },
      ],
    });

    expect(() => toProviderRequestPatchMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects a message with missing parts", () => {
    const message = createMessage();
    Reflect.set(message, "parts", undefined);

    expect(() => toProviderRequestPatchMessage(message)).toThrow(ProviderRequestContentError);
  });

  it("rejects a user message with only blank text", () => {
    expect(() =>
      toProviderRequestPatchMessage(createMessage({ role: "user", parts: [{ type: "text", text: " \t\n" }] })),
    ).toThrow(ProviderRequestContentError);
  });

  it("rejects an assistant message with only blank reasoning", () => {
    expect(() =>
      toProviderRequestPatchMessage(
        createMessage({
          role: "assistant",
          parts: [{ id: buildPartId("reasoning-part"), type: "reasoning", thinking: " \t\n" }],
        }),
      ),
    ).toThrow(ProviderRequestContentError);
  });

  it("rejects a text attachment whose body is blank", () => {
    expect(() =>
      toProviderRequestPatchMessage(
        createMessage({
          role: "user",
          parts: [{ type: "text_attachment", filename: buildTextAttachmentFilename("notes.md"), text: " " }],
        }),
      ),
    ).toThrow(ProviderRequestContentError);
  });
});
