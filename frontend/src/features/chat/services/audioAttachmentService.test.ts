import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockMediaUploadResult } from "@/features/chat/test-utils";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";
import { uploadAudio } from "./audioAttachmentService";

vi.mock("@/types/api/sdk.gen", () => ({
  uploadMediaApiMediaUploadsPost: vi.fn(),
}));

describe("uploadAudio", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uploads WAV as raw audio and returns the provider format", async () => {
    const source = new File(["audio"], "recording.wav", { type: "audio/wav" });
    vi.mocked(uploadMediaApiMediaUploadsPost).mockResolvedValueOnce(
      createMockMediaUploadResult(buildMediaAssetId("11111111-1111-4111-8111-111111111111")),
    );

    await expect(uploadAudio(source, "audio/wav")).resolves.toMatchObject({
      mimeType: "audio/wav",
      format: "wav",
    });
    expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          file: expect.any(File),
          purpose: "audio",
          processing_source: "raw",
        }),
      }),
    );
  });

  it("rejects formats without a generated provider mapping before upload", async () => {
    await expect(uploadAudio(new File(["audio"], "recording.ogg", { type: "audio/ogg" }), "audio/ogg")).rejects.toThrow(
      "Unsupported audio MIME type",
    );
    expect(uploadMediaApiMediaUploadsPost).not.toHaveBeenCalled();
  });
});
