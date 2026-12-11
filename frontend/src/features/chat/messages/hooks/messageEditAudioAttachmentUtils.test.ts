import { describe, expect, it } from "vitest";
import type { UploadedAudio } from "@/features/chat/services/audioAttachmentService";
import { buildByteSize, buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { RenderableInputAudioPart } from "@/types/chat";
import {
  createPendingEditAudio,
  getKnownOriginalBytes,
  markEditAudioUploaded,
  pendingEditAudioToPart,
} from "./messageEditAudioAttachmentUtils";

describe("pendingEditAudioToPart", () => {
  it("keeps the original filename in the optimistic audio part", () => {
    const file = new File(["source"], "recording.wav", { type: "audio/wav" });
    const pending = createPendingEditAudio(file, "audio/wav", "wav");
    const uploaded: UploadedAudio = {
      uploadId: buildMediaAssetId("upload-id"),
      pendingKey: buildMediaAssetId("pending-key"),
      expiresAt: null,
      blob: file,
      mimeType: "audio/wav",
      format: "wav",
    };

    const part = pendingEditAudioToPart(markEditAudioUploaded(pending, uploaded));

    expect(part.filename).toBe("recording.wav");
    expect(part.media_asset_id).toBe(uploaded.pendingKey);
  });
});

describe("getKnownOriginalBytes", () => {
  const retainedAudio = (
    originalSizeBytes: RenderableInputAudioPart["original_size_bytes"],
  ): RenderableInputAudioPart => ({
    id: buildPartId(`part-${String(originalSizeBytes)}`),
    type: "input_audio",
    media_type: "audio/wav",
    format: "wav",
    media_asset_id: buildMediaAssetId(`asset-${String(originalSizeBytes)}`),
    filename: null,
    original_size_bytes: originalSizeBytes,
  });

  it("sums known retained sizes and excludes unknown ones instead of counting them as zero", () => {
    const pending = createPendingEditAudio(new File(["abcd"], "new.wav", { type: "audio/wav" }), "audio/wav", "wav");

    expect(getKnownOriginalBytes([retainedAudio(buildByteSize(100)), retainedAudio(null)], [pending])).toBe(104);
  });
});
