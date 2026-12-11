import { describe, expect, it } from "vitest";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { trustedByteSize, trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import type { AttachmentInputItem } from "./attachmentIngestion";
import {
  buildTextAttachmentParts,
  decodeAsText,
  ingestRawTextAttachment,
  ingestTextAttachmentItems,
  PASTED_TEXT_ATTACHMENT_FILENAME,
  type TextAttachmentLimits,
  validateEditedFilename,
  validateEditedText,
} from "./textFileIngestion";

const file = (name: string, content = "hello", type = "text/plain") => new File([content], name, { type });

const LIMITS: TextAttachmentLimits = {
  messageMaxBytes: trustedByteSize(2048),
};

let clientIdCounter = 0;
const createClientId = () => trustedClientAttachmentId(`client-${clientIdCounter++}`);

const emptyContext = () => ({ currentTotalBytes: trustedByteSize(0) });
const ingest = (items: AttachmentInputItem[], context = emptyContext(), limits = LIMITS) =>
  ingestTextAttachmentItems(items, context, limits, createClientId);

describe("decodeAsText", () => {
  it("decodes clean UTF-8 content regardless of name or MIME", async () => {
    expect(await decodeAsText(file("notes", "hello world", ""))).toBe("hello world");
    expect(await decodeAsText(file("photo.png", "hello world", "image/png"))).toBe("hello world");
  });

  it("returns null when the decoded content is mostly replacement characters", async () => {
    const binaryLikeContent = "\uFFFD".repeat(100);
    expect(await decodeAsText(file("notes.txt", binaryLikeContent))).toBeNull();
  });
});

describe("ingestTextAttachmentItems", () => {
  it("accepts a valid text file and decodes its content", async () => {
    const result = await ingest([{ kind: "file", file: file("notes.md", "hello world") }]);
    expect(result.rejected).toEqual([]);
    expect(result.accepted).toHaveLength(1);
    expect(result.accepted[0]).toMatchObject({ name: "notes.md", text: "hello world" });
  });

  it("accepts a text-decodable file regardless of its extension", async () => {
    const result = await ingest([{ kind: "file", file: file("data.csv", "a,b,c") }]);
    expect(result.rejected).toEqual([]);
    expect(result.accepted).toHaveLength(1);
    expect(result.accepted[0]).toMatchObject({ name: "data.csv", text: "a,b,c" });
  });

  it("rejects directories", async () => {
    const item = { kind: "directory", name: "folder" } as const;
    const result = await ingest([item]);
    expect(result.rejected).toEqual([{ item, reason: "directory" }]);
  });

  it("rejects empty files", async () => {
    const emptyFile = file("empty.txt", "");
    const result = await ingest([{ kind: "file", file: emptyFile }]);
    expect(result.rejected).toEqual([{ item: { kind: "file", file: emptyFile }, reason: "empty_file" }]);
  });

  it("rejects files once the combined size limit is exceeded, even when under the per-file limit", async () => {
    // Below maxBytesPerFile (1024) on its own, but pushes currentTotalBytes (already at totalMaxBytes) over the total.
    const content = "x".repeat(10);
    const item = { kind: "file", file: file("notes.txt", content) } as const;
    const result = await ingest([item], { currentTotalBytes: LIMITS.messageMaxBytes });
    expect(result.rejected).toEqual([{ item, reason: "total_size_limit" }]);
  });

  it("rejects files exceeding the message text size limit", async () => {
    const bigContent = "x".repeat(LIMITS.messageMaxBytes + 1);
    const item = { kind: "file", file: file("notes.txt", bigContent) } as const;
    const result = await ingest([item]);
    expect(result.rejected).toEqual([{ item, reason: "total_size_limit" }]);
  });

  it("rejects content that decodes with excessive replacement characters (binary masquerading as text)", async () => {
    const binaryLikeContent = "\uFFFD".repeat(100);
    const item = { kind: "file", file: file("notes.txt", binaryLikeContent) } as const;
    const result = await ingest([item]);
    expect(result.rejected).toEqual([{ item, reason: "invalid_encoding" }]);
  });

  it("rejects a text file with an invalid filename", async () => {
    const item = { kind: "file", file: file("dir/notes.txt", "hello") } as const;
    const result = await ingest([item]);
    expect(result.rejected).toEqual([{ item, reason: "invalid_filename" }]);
  });

  it("accepts content with a small ratio of replacement characters", async () => {
    const mostlyValidContent = `${"x".repeat(200)}\uFFFD`;
    const result = await ingest([{ kind: "file", file: file("notes.txt", mostlyValidContent) }]);
    expect(result.rejected).toEqual([]);
    expect(result.accepted).toHaveLength(1);
  });

  it("accepts more than twenty files while the combined byte total stays within the limit", async () => {
    const items = Array.from({ length: 21 }, (_, index) => ({
      kind: "file" as const,
      file: file(`${index}.txt`, "x"),
    }));
    const result = await ingest(items);

    expect(result.accepted).toHaveLength(21);
    expect(result.rejected).toEqual([]);
  });
});

describe("ingestRawTextAttachment", () => {
  it("accepts pasted text with the fixed filename and UTF-8 byte size", () => {
    const result = ingestRawTextAttachment(
      "hello 😊",
      { currentTotalBytes: trustedByteSize(0) },
      LIMITS,
      createClientId,
    );

    expect(result.rejected).toEqual([]);
    expect(result.accepted).toHaveLength(1);
    expect(result.accepted[0]).toMatchObject({
      name: PASTED_TEXT_ATTACHMENT_FILENAME,
      sizeBytes: trustedByteSize(new Blob(["hello 😊"]).size),
      text: "hello 😊",
    });
  });

  it("rejects empty pasted text", () => {
    const result = ingestRawTextAttachment("", { currentTotalBytes: trustedByteSize(0) }, LIMITS, createClientId);

    expect(result.accepted).toEqual([]);
    expect(result.rejected[0]?.reason).toBe("empty_file");
  });

  it("accepts pasted text regardless of the number of existing attachments", () => {
    const result = ingestRawTextAttachment("hello", { currentTotalBytes: trustedByteSize(0) }, LIMITS, createClientId);

    expect(result.accepted).toHaveLength(1);
    expect(result.rejected).toEqual([]);
  });

  it("rejects pasted text over the combined size limit", () => {
    const result = ingestRawTextAttachment(
      "hello",
      { currentTotalBytes: LIMITS.messageMaxBytes },
      LIMITS,
      createClientId,
    );

    expect(result.accepted).toEqual([]);
    expect(result.rejected[0]?.reason).toBe("total_size_limit");
  });
});

describe("buildTextAttachmentParts", () => {
  it("returns an empty array when there are no files", () => {
    expect(buildTextAttachmentParts([])).toEqual([]);
  });

  it("converts a single file into a TextAttachmentPart", () => {
    const result = buildTextAttachmentParts([
      {
        clientId: trustedClientAttachmentId("1"),
        name: trustedTextAttachmentFilename("notes.md"),
        sizeBytes: trustedByteSize(5),
        text: "TODO: x",
      },
    ]);
    expect(result).toHaveLength(1);
    expect(result[0]).toMatchObject({ type: "text_attachment", filename: "notes.md", text: "TODO: x" });
    expect(result[0]?.id).toBeTruthy();
  });

  it("converts multiple files, preserving order", () => {
    const result = buildTextAttachmentParts([
      {
        clientId: trustedClientAttachmentId("1"),
        name: trustedTextAttachmentFilename("a.txt"),
        sizeBytes: trustedByteSize(1),
        text: "A",
      },
      {
        clientId: trustedClientAttachmentId("2"),
        name: trustedTextAttachmentFilename("b.txt"),
        sizeBytes: trustedByteSize(1),
        text: "B",
      },
    ]);
    expect(result.map((part) => part.filename)).toEqual(["a.txt", "b.txt"]);
    expect(result.map((part) => part.text)).toEqual(["A", "B"]);
  });
});

describe("validateEditedText", () => {
  const context = (otherFilesTotalBytes = 0) => ({
    otherFilesTotalBytes: trustedByteSize(otherFilesTotalBytes),
  });

  it("accepts a non-empty edit within limits", () => {
    expect(validateEditedText("hello world", context(), LIMITS)).toEqual({ ok: true });
  });

  it("rejects an empty edit as a distinct empty_text reason", () => {
    expect(validateEditedText("", context(), LIMITS)).toEqual({ ok: false, reason: "empty_text" });
  });

  it("rejects a whitespace-only edit as empty_text", () => {
    expect(validateEditedText("   \n\t", context(), LIMITS)).toEqual({ ok: false, reason: "empty_text" });
  });

  it("rejects an edit exceeding the message text size limit", () => {
    const bigText = "x".repeat(LIMITS.messageMaxBytes + 1);
    expect(validateEditedText(bigText, context(), LIMITS)).toEqual({ ok: false, reason: "total_size_limit" });
  });

  it("rejects an edit that would exceed the total size limit alongside other files", () => {
    const otherFilesTotalBytes = LIMITS.messageMaxBytes - 5;
    const text = "x".repeat(10);
    expect(validateEditedText(text, context(otherFilesTotalBytes), LIMITS)).toEqual({
      ok: false,
      reason: "total_size_limit",
    });
  });

  it("rejects a text edit when the message-wide size limit would be exceeded", () => {
    const otherFilesTotalBytes = LIMITS.messageMaxBytes;
    const bigText = "x".repeat(LIMITS.messageMaxBytes + 1);
    expect(validateEditedText(bigText, context(otherFilesTotalBytes), LIMITS)).toEqual({
      ok: false,
      reason: "total_size_limit",
    });
  });
});

describe("validateEditedFilename", () => {
  it("accepts a non-empty filename", () => {
    expect(validateEditedFilename("notes.md")).toEqual({ ok: true });
  });

  it("accepts a filename at the 255-byte limit", () => {
    expect(validateEditedFilename(`${"a".repeat(251)}.txt`)).toEqual({ ok: true });
  });

  it("rejects an empty filename", () => {
    expect(validateEditedFilename("")).toEqual({ ok: false, reason: "empty_filename" });
  });

  it("rejects a whitespace-only filename", () => {
    expect(validateEditedFilename("   ")).toEqual({ ok: false, reason: "empty_filename" });
  });

  it.each(["dir/notes.md", "dir\\notes.md", ".", "..", "bad\nname.txt", "bad\u0085name.txt", "a".repeat(256)])(
    "rejects invalid filename %s",
    (filename) => {
      expect(validateEditedFilename(filename)).toEqual({ ok: false, reason: "invalid_filename" });
    },
  );
});
