import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import { buildClientAttachmentId } from "@/test/utils/semantic-type-builders";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { useTextFileAttachment } from "./useTextFileAttachment";

const file = (name: string, content = "hello") => new File([content], name, { type: "text/plain" });
const fileItem = (name: string, content = "hello"): AttachmentInputItem => ({
  kind: "file",
  file: file(name, content),
});

const LIMITS = { messageMaxBytes: trustedByteSize(2048) };

describe("useTextFileAttachment", () => {
  it("starts empty", () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));
    expect(result.current.attachedTextFiles).toEqual([]);
    expect(result.current.hasTextFiles).toBe(false);
    expect(result.current.totalBytes).toBe(0);
  });

  it("ingests accepted files into state", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("notes.md", "hello world")]);
    });

    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
    expect(result.current.attachedTextFiles[0]).toMatchObject({ name: "notes.md", text: "hello world" });
    expect(result.current.hasTextFiles).toBe(true);
  });

  it("accumulates byte context across successive ingest calls without a count limit", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("first.txt")]);
    });
    await act(async () => {
      await result.current.ingest([fileItem("second.txt")]);
    });

    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(2));

    const thirdResult = await act(async () => result.current.ingest([fileItem("third.txt")]));
    expect(thirdResult.rejected).toEqual([]);
    expect(thirdResult.accepted).toHaveLength(1);
    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(3));
  });

  it("removes a file by clientId", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("notes.md")]);
    });
    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));

    const clientId = result.current.attachedTextFiles[0]?.clientId;
    act(() => {
      if (clientId) result.current.removeTextFile(clientId);
    });

    expect(result.current.attachedTextFiles).toEqual([]);
  });

  it("attaches pasted text into state", () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    act(() => {
      result.current.attachText("pasted body");
    });

    expect(result.current.attachedTextFiles).toHaveLength(1);
    expect(result.current.attachedTextFiles[0]).toMatchObject({ name: "pasted-text.txt", text: "pasted body" });
  });

  it("restores a text file by removing it and returning the removed file", () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    act(() => {
      result.current.attachText("pasted body");
    });
    const clientId = result.current.attachedTextFiles[0]?.clientId;

    let restored = null;
    act(() => {
      if (clientId) restored = result.current.restoreTextFile(clientId);
    });

    expect(restored).toMatchObject({ name: "pasted-text.txt", text: "pasted body" });
    expect(result.current.attachedTextFiles).toEqual([]);
  });

  it("returns null when restoring an unknown text file", () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    expect(result.current.restoreTextFile(buildClientAttachmentId("missing"))).toBeNull();
  });

  it("clears all attached files", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("a.txt"), fileItem("b.txt")]);
    });
    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(2));

    act(() => {
      result.current.clearTextFiles();
    });

    expect(result.current.attachedTextFiles).toEqual([]);
    expect(result.current.hasTextFiles).toBe(false);
  });

  it("builds TextAttachmentPart payloads from attached files", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("notes.md", "TODO: x")]);
    });
    await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));

    const parts = result.current.buildTextAttachmentParts();
    expect(parts).toHaveLength(1);
    expect(parts[0]).toMatchObject({ type: "text_attachment", filename: "notes.md", text: "TODO: x" });
  });

  it("tracks total bytes across attached files", async () => {
    const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

    await act(async () => {
      await result.current.ingest([fileItem("a.txt", "aaa"), fileItem("b.txt", "bb")]);
    });

    await waitFor(() => expect(result.current.totalBytes).toBe(5));
  });

  describe("editTextFile", () => {
    it("replaces the text and recomputes sizeBytes for the target file, preserving clientId/name identity", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("notes.md", "hello")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
      const clientId = result.current.attachedTextFiles[0]?.clientId;
      if (!clientId) throw new Error("expected clientId");

      let editResult: unknown;
      act(() => {
        editResult = result.current.editTextFile(clientId, "hello world, edited", "notes.md");
      });

      expect(editResult).toEqual({ ok: true, identity: clientId });
      expect(result.current.attachedTextFiles).toHaveLength(1);
      expect(result.current.attachedTextFiles[0]).toMatchObject({
        clientId,
        name: "notes.md",
        text: "hello world, edited",
      });
      expect(result.current.attachedTextFiles[0]?.sizeBytes).toBe(new Blob(["hello world, edited"]).size);
    });

    it("replaces the filename and keeps clientId as the identity", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("notes.md", "hello")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
      const clientId = result.current.attachedTextFiles[0]?.clientId;
      if (!clientId) throw new Error("expected clientId");

      let editResult: unknown;
      act(() => {
        editResult = result.current.editTextFile(clientId, "hello", "renamed.md");
      });

      expect(editResult).toEqual({ ok: true, identity: clientId });
      expect(result.current.attachedTextFiles[0]?.name).toBe("renamed.md");
    });

    it("rejects an empty filename and leaves state unchanged", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("notes.md", "hello")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
      const clientId = result.current.attachedTextFiles[0]?.clientId;
      if (!clientId) throw new Error("expected clientId");

      let editResult: unknown;
      act(() => {
        editResult = result.current.editTextFile(clientId, "hello", "   ");
      });

      expect(editResult).toEqual({ ok: false, reason: "empty_filename" });
      expect(result.current.attachedTextFiles[0]?.name).toBe("notes.md");
    });

    it("does not affect other attached files", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("a.txt", "aaa"), fileItem("b.txt", "bbb")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(2));
      const targetId = result.current.attachedTextFiles[0]?.clientId;
      if (!targetId) throw new Error("expected clientId");

      act(() => {
        result.current.editTextFile(targetId, "edited", "a.txt");
      });

      expect(result.current.attachedTextFiles[1]).toMatchObject({ name: "b.txt", text: "bbb" });
    });

    it("rejects an empty edit and leaves state unchanged", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("notes.md", "hello")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
      const clientId = result.current.attachedTextFiles[0]?.clientId;
      if (!clientId) throw new Error("expected clientId");

      let editResult: unknown;
      act(() => {
        editResult = result.current.editTextFile(clientId, "   ", "notes.md");
      });

      expect(editResult).toEqual({ ok: false, reason: "empty_text" });
      expect(result.current.attachedTextFiles[0]?.text).toBe("hello");
    });

    it("rejects an edit exceeding the per-file size limit and leaves state unchanged", async () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      await act(async () => {
        await result.current.ingest([fileItem("notes.md", "hello")]);
      });
      await waitFor(() => expect(result.current.attachedTextFiles).toHaveLength(1));
      const clientId = result.current.attachedTextFiles[0]?.clientId;
      if (!clientId) throw new Error("expected clientId");

      let editResult: unknown;
      act(() => {
        editResult = result.current.editTextFile(clientId, "x".repeat(LIMITS.messageMaxBytes + 1), "notes.md");
      });

      expect(editResult).toEqual({ ok: false, reason: "total_size_limit" });
      expect(result.current.attachedTextFiles[0]?.text).toBe("hello");
    });

    it("returns attachment_not_found for an unknown clientId", () => {
      const { result } = renderHook(() => useTextFileAttachment({ limits: LIMITS }));

      const editResult = result.current.editTextFile(buildClientAttachmentId("missing"), "hello", "notes.md");

      expect(editResult).toEqual({ ok: false, reason: "attachment_not_found" });
    });
  });
});
