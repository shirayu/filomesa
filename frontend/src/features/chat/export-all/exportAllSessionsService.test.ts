import { beforeEach, describe, expect, it, vi } from "vitest";
import { downloadBlob } from "@/lib/downloadFile";
import { parseExportJobId } from "@/types/semantic-types.gen";
import { downloadExportAllSessionsJobWithFilename, parseExportDownloadFilename } from "./exportAllSessionsService";

vi.mock("@/lib/downloadFile", () => ({ downloadBlob: vi.fn() }));

const { mockDownload } = vi.hoisted(() => ({
  mockDownload: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  downloadExportJobApiExportsJobIdDownloadGet: mockDownload,
}));

describe("export download filename contract", () => {
  beforeEach(() => {
    mockDownload.mockReset();
    vi.mocked(downloadBlob).mockReset();
  });

  it("decodes an RFC 5987 filename and rejects unsafe path values", () => {
    expect(parseExportDownloadFilename("attachment; filename*=UTF-8''sessions%20export.zip")).toBe(
      "sessions export.zip",
    );
    expect(parseExportDownloadFilename('attachment; filename="sessions.zip"')).toBe("sessions.zip");
    expect(parseExportDownloadFilename('attachment; filename="../sessions.zip"')).toBeNull();
    expect(parseExportDownloadFilename(null)).toBeNull();
  });

  it("requires a valid backend Content-Disposition header before returning an archive", async () => {
    const archive = new Blob(["archive"], { type: "application/zip" });
    mockDownload.mockResolvedValue({
      data: archive,
      response: new Response(archive, {
        headers: { "Content-Disposition": "attachment; filename*=UTF-8''account%20export.zip" },
      }),
    });

    await expect(
      downloadExportAllSessionsJobWithFilename(parseExportJobId("00000000-0000-4000-8000-000000000001")),
    ).resolves.toEqual({
      archive,
      filename: "account export.zip",
    });
    expect(downloadBlob).not.toHaveBeenCalled();
  });

  it("fails closed when the response omits Content-Disposition", async () => {
    const archive = new Blob(["archive"], { type: "application/zip" });
    mockDownload.mockResolvedValue({ data: archive, response: new Response(archive) });

    await expect(
      downloadExportAllSessionsJobWithFilename(parseExportJobId("00000000-0000-4000-8000-000000000001")),
    ).rejects.toThrow("Export download returned no valid filename");
  });
});
