import { describe, expect, it } from "vitest";
import { buildChatExportZip } from "./chatExportZip";

describe("buildChatExportZip", () => {
  it("creates a ZIP containing the requested UTF-8 file", async () => {
    const filename = "chat.json";
    const content = '{"title":"\\u4e00\\u6642\\u30c1\\u30e3\\u30c3\\u30c8"}';
    const blob = buildChatExportZip(filename, content);
    const archive = new Uint8Array(await blob.arrayBuffer());
    const view = new DataView(archive.buffer);
    const filenameLength = view.getUint16(26, true);
    const contentLength = view.getUint32(22, true);
    const decoder = new TextDecoder();

    expect(blob.type).toBe("application/zip");
    expect(view.getUint32(0, true)).toBe(0x04034b50);
    expect(decoder.decode(archive.slice(30, 30 + filenameLength))).toBe(filename);
    expect(decoder.decode(archive.slice(30 + filenameLength, 30 + filenameLength + contentLength))).toBe(content);
    expect(view.getUint32(30 + filenameLength + contentLength, true)).toBe(0x02014b50);
  });
});
