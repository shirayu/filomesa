import { describe, expect, it } from "vitest";
import {
  AUDIO_MAX_BYTES,
  AUDIO_MAX_PER_MESSAGE,
  IMAGE_MAX_PER_MESSAGE,
  IMAGE_TOTAL_MAX_BYTES,
} from "@/types/api/contracts.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import {
  type AttachmentInputItem,
  classifyAttachmentKind,
  ingestAttachmentItems,
  ingestAudioAttachmentItems,
  splitAttachmentItemsByKind,
} from "./attachmentIngestion";

const file = (name: string, size = 1, type = "image/png") => {
  const value = new File([size === 0 ? "" : "x"], name, { type });
  Object.defineProperty(value, "size", { value: size });
  return value;
};
const ingest = (items: AttachmentInputItem[], currentCount = 0, currentOriginalBytes = parseByteSize(0)) =>
  ingestAttachmentItems(items, { currentCount, currentOriginalBytes });

describe("ingestAttachmentItems", () => {
  it("accepts supported files", async () => {
    const image = file("image.png");
    await expect(ingest([{ kind: "file", file: image }])).resolves.toEqual({ accepted: [image], rejected: [] });
  });

  it.each([
    ["directory", { kind: "directory", name: "photos" } as const],
    ["empty_file", { kind: "file", file: file("empty.png", 0) } as const],
    ["unsupported_type", { kind: "file", file: file("text.txt", 1, "text/plain") } as const],
    ["unsupported_type", { kind: "file", file: file("unknown.png", 1, "") } as const],
  ] as const)("rejects invalid input with %s", async (reason, item) => {
    const result = await ingest([item]);
    expect(result.rejected).toEqual([{ item, reason }]);
  });

  it("partially accepts files in input order up to the count limit", async () => {
    const first = file("first.png");
    const second = file("second.png");
    const result = await ingest(
      [
        { kind: "file", file: first },
        { kind: "file", file: second },
      ],
      IMAGE_MAX_PER_MESSAGE - 1,
    );
    expect(result.accepted).toEqual([first]);
    expect(result.rejected).toEqual([{ item: { kind: "file", file: second }, reason: "max_count" }]);
  });

  it("partially accepts files in input order up to the size limit", async () => {
    const first = file("first.png", 2);
    const second = file("second.png", 2);
    const result = await ingest(
      [
        { kind: "file", file: first },
        { kind: "file", file: second },
      ],
      0,
      parseByteSize(IMAGE_TOTAL_MAX_BYTES - 2),
    );
    expect(result.accepted).toEqual([first]);
    expect(result.rejected[0]?.reason).toBe("total_size_limit");
  });

  it("handles mixed and empty input", async () => {
    const image = file("image.png");
    const invalid = file("text.txt", 1, "text/plain");
    await expect(
      ingest([
        { kind: "file", file: invalid },
        { kind: "file", file: image },
      ]),
    ).resolves.toEqual({
      accepted: [image],
      rejected: [{ item: { kind: "file", file: invalid }, reason: "unsupported_type" }],
    });
    await expect(ingest([])).resolves.toEqual({ accepted: [], rejected: [] });
  });
});

describe("classifyAttachmentKind", () => {
  it("classifies a file with recognized image magic bytes as image", async () => {
    const pngSignature = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    const image = new File([pngSignature], "photo.png", { type: "image/png" });
    await expect(classifyAttachmentKind(image)).resolves.toEqual({ kind: "image" });
  });

  it("classifies a file that decodes cleanly as text when it isn't an image", async () => {
    const textFile = new File(["hello world"], "notes.whatever", { type: "" });
    await expect(classifyAttachmentKind(textFile)).resolves.toEqual({ kind: "text", text: "hello world" });
  });

  it.each(["audio/wav", "audio/mpeg", "audio/ogg"])("classifies %s as audio", async (type) => {
    const audio = file(`recording.${type === "audio/mpeg" ? "mp3" : type.slice(6)}`, 1, type);
    await expect(classifyAttachmentKind(audio)).resolves.toEqual({ kind: "audio" });
  });

  it("classifies a file that is neither a recognized image nor valid text as unsupported", async () => {
    const binaryLikeContent = "\uFFFD".repeat(100);
    const binaryFile = new File([binaryLikeContent], "unknown.bin", { type: "" });
    await expect(classifyAttachmentKind(binaryFile)).resolves.toEqual({ kind: "unsupported" });
  });
});

describe("splitAttachmentItemsByKind", () => {
  it("routes directories to the image pipeline unchanged", async () => {
    const directory = { kind: "directory", name: "photos" } as const;
    const result = await splitAttachmentItemsByKind([directory]);
    expect(result).toEqual({ imageItems: [directory], audioItems: [], textItems: [], unsupported: [] });
  });

  it("routes files across image, text, and unsupported buckets", async () => {
    const pngSignature = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    const image = new File([pngSignature], "photo.png", { type: "image/png" });
    const text = new File(["hello world"], "notes.md", { type: "" });
    const binary = new File(["\uFFFD".repeat(100)], "unknown.bin", { type: "" });

    const imageItem = { kind: "file", file: image } as const;
    const textItem = { kind: "file", file: text } as const;
    const binaryItem = { kind: "file", file: binary } as const;

    const result = await splitAttachmentItemsByKind([imageItem, textItem, binaryItem]);
    expect(result.imageItems).toEqual([imageItem]);
    expect(result.audioItems).toEqual([]);
    expect(result.textItems).toEqual([textItem]);
    expect(result.unsupported).toEqual([{ item: binaryItem, reason: "unsupported_type" }]);
  });

  it("rejects audio at the classification boundary when its model capability is unavailable", async () => {
    const audioItem = { kind: "file" as const, file: file("recording.wav", 1, "audio/wav") };
    await expect(splitAttachmentItemsByKind([audioItem], { audioEnabled: false })).resolves.toEqual({
      imageItems: [],
      audioItems: [],
      textItems: [],
      unsupported: [{ item: audioItem, reason: "model_unsupported" }],
    });
  });
});

describe("ingestAudioAttachmentItems", () => {
  const ingestAudio = (items: AttachmentInputItem[], currentCount = 0) =>
    ingestAudioAttachmentItems(items, { currentCount, currentOriginalBytes: parseByteSize(0) });

  it("accepts WAV and MP3 but rejects OGG before upload", async () => {
    const wav = file("recording.wav", 1, "audio/wav");
    const mp3 = file("recording.mp3", 1, "audio/mpeg");
    const ogg = file("recording.ogg", 1, "audio/ogg");
    await expect(ingestAudio([{ kind: "file", file: wav }])).resolves.toEqual({
      accepted: [{ file: wav, mimeType: "audio/wav", format: "wav" }],
      rejected: [],
    });
    await expect(ingestAudio([{ kind: "file", file: mp3 }])).resolves.toEqual({
      accepted: [{ file: mp3, mimeType: "audio/mpeg", format: "mp3" }],
      rejected: [],
    });
    await expect(ingestAudio([{ kind: "file", file: ogg }])).resolves.toEqual({
      accepted: [],
      rejected: [{ item: { kind: "file", file: ogg }, reason: "unsupported_audio_format" }],
    });
  });

  it("keeps the sniffed MIME when the browser-reported MIME is wrong", async () => {
    const wavSignature = new Uint8Array([0x52, 0x49, 0x46, 0x46, 0x24, 0x00, 0x00, 0x00, 0x57, 0x41, 0x56, 0x45]);
    const wav = new File([wavSignature], "recording.wav", { type: "audio/ogg" });

    await expect(ingestAudio([{ kind: "file", file: wav }])).resolves.toEqual({
      accepted: [{ file: wav, mimeType: "audio/wav", format: "wav" }],
      rejected: [],
    });
  });

  it("enforces generated audio count and byte limits", async () => {
    const audio = file("recording.wav", Number(AUDIO_MAX_BYTES) + 1, "audio/wav");
    await expect(ingestAudio([{ kind: "file", file: audio }], AUDIO_MAX_PER_MESSAGE)).resolves.toEqual({
      accepted: [],
      rejected: [{ item: { kind: "file", file: audio }, reason: "max_count" }],
    });
    await expect(ingestAudio([{ kind: "file", file: audio }])).resolves.toEqual({
      accepted: [],
      rejected: [{ item: { kind: "file", file: audio }, reason: "file_size_limit" }],
    });
  });
});
