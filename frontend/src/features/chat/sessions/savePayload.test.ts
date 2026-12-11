import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildByteSize, buildMediaAssetId, buildPartId, buildTokenCount } from "@/test/utils/semantic-type-builders";
import {
  parsePartId,
  parseSessionRevision,
  trustedDurationMilliseconds,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { buildMessage, testMessageId } from "./chatSessionService.test-helpers";
import {
  buildCreateChatSessionRequest,
  buildExportTemporaryChatRequest,
  buildUpdateChatSessionRequest,
} from "./savePayload";

describe("save payload contract", () => {
  let consoleDebugSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    consoleDebugSpy = vi.spyOn(console, "debug").mockImplementation(() => {});
  });

  afterEach(() => {
    consoleDebugSpy.mockRestore();
  });

  it("builds CreateChatSessionRequest without UI-only message fields", () => {
    const request = buildCreateChatSessionRequest(
      [
        buildMessage({
          id: "msg-1",
          isStreaming: true,
          parts: [{ type: "text", text: "streaming text" }],
        }),
      ],
      "Session title",
    );

    expect(request).toEqual({
      session_title: "Session title",
      messages: [
        {
          id: testMessageId("msg-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          role: "user",
          parts: [{ type: "text", text: "streaming text" }],
          generation_request: null,
          generation_result: null,
          generation_telemetry: null,
          continuation_source_message_id: null,
          edited_source_message_id: null,
        },
      ],
    });
    expect(request.messages[0]).not.toHaveProperty("isStreaming");
  });

  it("does not expose persisted create intent in frontend payloads", () => {
    const request = buildCreateChatSessionRequest([buildMessage({ id: "msg-1" })], "Session title");

    expect(request).not.toHaveProperty("create_intent");
  });

  it("builds a temporary export request with every content part and generation field", () => {
    const request = buildExportTemporaryChatRequest(
      [
        buildMessage({
          id: "msg-1",
          role: "assistant",
          parts: [
            { type: "text", text: "Answer" },
            {
              id: buildPartId("output-audio-part"),
              type: "output_audio",
              media_asset_id: buildMediaAssetId("audio-asset"),
              media_type: "audio/mpeg",
              transcript: "spoken answer",
              export_relative_path: "media/output.mp3",
            },
            {
              id: buildPartId("document-part"),
              type: "document",
              media_asset_id: buildMediaAssetId("document-asset"),
              media_type: "application/pdf",
              title: "Reference",
              export_relative_path: "media/reference.pdf",
            },
            { id: buildPartId("unknown-part"), type: "future_part", payload: { value: 1 } },
          ],
          generation_request: { model: "model-1" },
          generation_result: { finish_reason: "stop" },
        }),
      ],
      "Temporary title",
    );

    expect(request).toEqual({
      session_title: "Temporary title",
      messages: [
        {
          id: testMessageId("msg-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          role: "assistant",
          parts: [
            { type: "text", text: "Answer" },
            {
              id: buildPartId("output-audio-part"),
              type: "output_audio",
              media_asset_id: buildMediaAssetId("audio-asset"),
              media_type: "audio/mpeg",
              transcript: "spoken answer",
            },
            {
              id: buildPartId("document-part"),
              type: "document",
              media_asset_id: buildMediaAssetId("document-asset"),
              media_type: "application/pdf",
              title: "Reference",
            },
            { id: buildPartId("unknown-part"), type: "future_part", payload: { value: 1 } },
          ],
          generation_request: { model: "model-1" },
          generation_result: { finish_reason: "stop" },
          generation_telemetry: null,
          continuation_source_message_id: null,
          edited_source_message_id: null,
        },
      ],
    });
  });

  it("includes expected revision for existing session updates", () => {
    const request = buildUpdateChatSessionRequest([buildMessage({ id: "msg-1" })], parseSessionRevision(4));

    expect(request).not.toHaveProperty("session_id");
    expect(request).not.toHaveProperty("session_title");
    expect(request.expected_revision).toBe(4);
  });

  it("projects response image and input-audio parts to asset references only", () => {
    const request = buildCreateChatSessionRequest([
      buildMessage({
        id: "msg-1",
        parts: [
          {
            id: buildPartId("image-part"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("asset-1"),
            filename: "photo.jpg",
            quality_hint: "high",
            original_size_bytes: buildByteSize(1024),
            display_url: "/media/display",
            full_url: "/media/full",
            download_url: "/media/download",
            export_relative_path: "media/photo.jpg",
          },
          {
            id: buildPartId("audio-part"),
            type: "input_audio",
            media_type: "audio/wav",
            media_asset_id: buildMediaAssetId("asset-2"),
            format: "wav",
            filename: "speech.wav",
            original_size_bytes: buildByteSize(2048),
            display_url: "/media/audio-display",
            full_url: "/media/audio-full",
            download_url: "/media/audio-download",
          },
        ],
      }),
    ]);

    expect(request.messages[0].parts).toStrictEqual([
      {
        id: buildPartId("image-part"),
        type: "image",
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("asset-1"),
        quality_hint: "high",
      },
      {
        id: buildPartId("audio-part"),
        type: "input_audio",
        media_type: "audio/wav",
        media_asset_id: buildMediaAssetId("asset-2"),
        format: "wav",
      },
    ]);
  });

  it("does not send unknown (null) asset metadata either", () => {
    const request = buildCreateChatSessionRequest([
      buildMessage({
        id: "msg-1",
        parts: [
          {
            id: buildPartId("image-part"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("asset-1"),
            filename: null,
            original_size_bytes: null,
          },
        ],
      }),
    ]);

    expect(request.messages[0].parts).toStrictEqual([
      {
        id: buildPartId("image-part"),
        type: "image",
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("asset-1"),
      },
    ]);
  });

  it("refuses to build a save request for part types the save contract rejects", () => {
    expect(() =>
      buildCreateChatSessionRequest([
        buildMessage({
          id: "msg-1",
          parts: [
            {
              id: buildPartId("document-part"),
              type: "document",
              media_asset_id: buildMediaAssetId("document-asset"),
              media_type: "application/pdf",
            },
          ],
        }),
      ]),
    ).toThrow('Cannot save a message part of type "document"');
  });

  it("projects image references in temporary export requests without response metadata", () => {
    const request = buildExportTemporaryChatRequest([
      buildMessage({
        id: "msg-1",
        parts: [
          {
            id: buildPartId("image-part"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("asset-1"),
            filename: "photo.jpg",
            original_size_bytes: buildByteSize(1024),
            display_url: "/media/display",
          },
        ],
      }),
    ]);

    expect(request.messages[0].parts).toStrictEqual([
      {
        id: buildPartId("image-part"),
        type: "image",
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("asset-1"),
      },
    ]);
  });

  it("keeps only telemetry refs that point to saved part ids while preserving message-level metrics", () => {
    const answerPartId = parsePartId("00000000-0000-4000-8000-000000000501");
    const reasoningPartId = parsePartId("00000000-0000-4000-8000-000000000502");
    const droppedPartId = parsePartId("00000000-0000-4000-8000-000000000503");
    const request = buildCreateChatSessionRequest([
      buildMessage({
        id: "msg-1",
        role: "assistant",
        parts: [
          { id: reasoningPartId, type: "reasoning", thinking: "Reasoning" },
          { id: answerPartId, type: "text", text: "Answer" },
        ],
        generation_telemetry: {
          started_at: "2026-07-05T10:00:00.000Z",
          completed_at: "2026-07-05T10:00:01.000Z",
          time_to_first_token_ms: trustedDurationMilliseconds(100),
          part_telemetry: {
            [answerPartId]: { source: "answer" },
            [droppedPartId]: { source: "reasoning" },
          },
          transition_telemetry: [
            {
              from_part_id: reasoningPartId,
              to_part_id: answerPartId,
              kind: "reasoning_to_answer",
              at: "2026-07-05T10:00:01.000Z",
            },
            {
              from_part_id: droppedPartId,
              to_part_id: answerPartId,
              kind: "reasoning_to_answer",
              at: "2026-07-05T10:00:02.000Z",
            },
            {
              from_part_id: answerPartId,
              to_part_id: null,
              kind: "reasoning_to_answer",
              at: "2026-07-05T10:00:03.000Z",
            },
          ],
        },
      }),
    ]);

    expect(request.messages[0].generation_telemetry).toEqual({
      started_at: "2026-07-05T10:00:00.000Z",
      completed_at: "2026-07-05T10:00:01.000Z",
      time_to_first_token_ms: 100,
      part_telemetry: { [answerPartId]: { source: "answer" } },
      transition_telemetry: [
        {
          from_part_id: reasoningPartId,
          to_part_id: answerPartId,
          kind: "reasoning_to_answer",
          at: "2026-07-05T10:00:01.000Z",
        },
        {
          from_part_id: answerPartId,
          to_part_id: null,
          kind: "reasoning_to_answer",
          at: "2026-07-05T10:00:03.000Z",
        },
      ],
    });
    expect(consoleDebugSpy).toHaveBeenCalledWith(
      "Dropped invalid generation telemetry references before saving chat message.",
      {
        messageId: testMessageId("msg-1"),
        droppedRefs: 2,
      },
    );
  });

  it("drops part-linked telemetry when saved parts do not expose ids", () => {
    const droppedPartId = parsePartId("00000000-0000-4000-8000-000000000601");
    const request = buildCreateChatSessionRequest([
      buildMessage({
        id: "msg-1",
        role: "assistant",
        parts: [{ type: "text", text: "Answer" }],
        generation_telemetry: {
          time_to_first_token_ms: trustedDurationMilliseconds(100),
          part_telemetry: { [droppedPartId]: { source: "answer" } },
          transition_telemetry: [{ from_part_id: droppedPartId, to_part_id: null, kind: "reasoning_to_answer" }],
        },
      }),
    ]);

    expect(request.messages[0].generation_telemetry).toEqual({
      started_at: null,
      completed_at: null,
      time_to_first_token_ms: 100,
      part_telemetry: null,
      transition_telemetry: null,
    });
    expect(consoleDebugSpy).toHaveBeenCalledWith(
      "Dropped invalid generation telemetry references before saving chat message.",
      {
        messageId: testMessageId("msg-1"),
        droppedRefs: 2,
      },
    );
  });

  it("sends Decision parts unchanged with the image reference of the same message", () => {
    const input = {
      id: parsePartId("00000000-0000-4000-8000-0000000000a1"),
      type: "decision_input" as const,
      model: trustedWireModelId("llama/decider"),
      state: { ticket: 7 },
      questions: { q1: { type: "noul" as const, instructions: "Is it urgent?" } },
    };
    const output = {
      id: parsePartId("00000000-0000-4000-8000-0000000000a2"),
      type: "decision_output" as const,
      model: trustedWireModelId("llama/decider"),
      answers: { q1: { type: "noul" as const, noul: 0.75 } },
      usage: { input_tokens: buildTokenCount(4), output_tokens: buildTokenCount(0) },
    };
    const image = {
      id: parsePartId("00000000-0000-4000-8000-0000000000a3"),
      type: "image" as const,
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-1"),
      filename: "a.png",
      original_size_bytes: buildByteSize(3),
    };

    const request = buildCreateChatSessionRequest([
      buildMessage({ id: "decision-user", role: "user", parts: [input, image] }),
      buildMessage({ id: "decision-assistant", role: "assistant", parts: [output] }),
    ]);

    expect(request.messages[0]?.parts).toEqual([
      input,
      {
        id: image.id,
        type: "image",
        media_type: "image/png",
        media_asset_id: image.media_asset_id,
      },
    ]);
    expect(request.messages[1]?.parts).toEqual([output]);
  });
});
