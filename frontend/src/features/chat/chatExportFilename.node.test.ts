import { describe, expect, it } from "vitest";
import { buildChatZipFilename } from "./chatExportFilename";

describe("buildChatZipFilename", () => {
  it("formats the UTC timestamp at second precision", () => {
    const exportDate = new Date("2025-01-01T00:00:00.987Z");

    expect(buildChatZipFilename(exportDate)).toBe("chat-export-2025-01-01T00-00-00.zip");
  });
});
