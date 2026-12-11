import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AttachmentFileRejectionReason, DropUnavailableReason } from "./attachmentIngestion";
import { useAttachmentIngestionFeedback } from "./useAttachmentIngestionFeedback";

const notify = vi.fn();

vi.mock("@/hooks/useNotifications", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/useNotifications")>();
  return { ...actual, useNotificationActions: () => ({ notify }), useChatNotificationScope: () => undefined };
});

describe("useAttachmentIngestionFeedback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("reports a complete rejection as an error notification with structured detail", () => {
    const invalid = new File(["text"], "invalid.txt", { type: "text/plain" });
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportIngestion({
        accepted: [],
        rejected: [{ item: { kind: "file", file: invalid }, reason: "unsupported_type" }],
      });
    });

    expect(notify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "error",
      source: "chat",
      message: "Items could not be attached (1)",
      details: { detail: "invalid.txt: This file type is not supported." },
    });
  });

  it("reports partial acceptance as a warning notification", () => {
    const valid = new File(["image"], "valid.png", { type: "image/png" });
    const invalid = new File(["text"], "invalid.txt", { type: "text/plain" });
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportIngestion({
        accepted: [valid],
        rejected: [{ item: { kind: "file", file: invalid }, reason: "unsupported_type" }],
      });
    });

    expect(notify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "warning",
      source: "chat",
      message: "Attached 1; rejected 1",
      details: { detail: "invalid.txt: This file type is not supported." },
    });
  });

  it("reports temporary unavailability as an info notification", () => {
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportUnavailable("upload_in_progress");
    });

    expect(notify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "info",
      source: "chat",
      message: "Wait for the current image upload to finish.",
    });
  });

  it.each<[AttachmentFileRejectionReason, string]>([
    ["directory", "Folders cannot be attached."],
    ["empty_file", "Empty files cannot be attached."],
    ["unsupported_type", "This file type is not supported."],
    ["invalid_encoding", "This file does not appear to be valid text and cannot be attached."],
    ["max_count", "The maximum attachment count has been reached."],
    ["total_size_limit", "The message text and attachments would exceed the message size limit."],
  ])("maps %s rejection feedback to its localized reason", (reason, message) => {
    const file = new File(["text"], "candidate.txt", { type: "text/plain" });
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportIngestion({
        accepted: [],
        rejected: [{ item: { kind: "file", file }, reason }],
      });
    });

    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "Items could not be attached (1)",
        details: { detail: `candidate.txt: ${message}` },
      }),
    );
  });

  it.each<[DropUnavailableReason, string]>([
    ["model_unsupported", "The selected model does not support images."],
    ["upload_in_progress", "Wait for the current image upload to finish."],
    ["saving", "Wait for the message edit to finish saving."],
    ["max_count", "The maximum image count has been reached."],
  ])("reports %s unavailability as information", (reason, message) => {
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportUnavailable(reason);
    });

    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ message }));
  });

  it("orders multiple rejections by feedback priority", () => {
    const unsupported = new File(["text"], "unsupported.bin", { type: "application/octet-stream" });
    const empty = new File([""], "empty.txt", { type: "text/plain" });
    const { result } = renderHook(() => useAttachmentIngestionFeedback());

    act(() => {
      result.current.reportIngestion({
        accepted: [],
        rejected: [
          { item: { kind: "file", file: unsupported }, reason: "unsupported_type" },
          { item: { kind: "directory", name: "folder" }, reason: "directory" },
          { item: { kind: "file", file: empty }, reason: "empty_file" },
        ],
      });
    });

    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "Items could not be attached (3)",
        details: {
          detail: [
            "folder: Folders cannot be attached.",
            "empty.txt: Empty files cannot be attached.",
            "unsupported.bin: This file type is not supported.",
          ].join("\n"),
        },
      }),
    );
  });
});
