import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import { buildMessageId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import {
  trustedByteSize,
  trustedTextAttachmentFilename,
  trustedTextAttachmentIdentity,
} from "@/types/semantic-types.gen";
import { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

const file = (name: string, content = "hello") => new File([content], name, { type: "text/plain" });
const fileItem = (name: string, content = "hello"): AttachmentInputItem => ({
  kind: "file",
  file: file(name, content),
});

const LIMITS = { messageMaxBytes: trustedByteSize(2048) };
const ta = trustedTextAttachmentFilename;
const tid = trustedTextAttachmentIdentity;

const message = (parts: Message["parts"] = []): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts,
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-01-01T00:00:00Z",
});

describe("useMessageEditTextAttachments", () => {
  it("starts empty", () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    expect(result.current.state.retainedTextAttachmentParts).toEqual([]);
    expect(result.current.state.pendingTextFiles).toEqual([]);
    expect(result.current.state.canSave).toBe(true);
  });

  it("begin() extracts existing TextAttachmentParts from the message as retained", () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    const existing = message([
      { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
    ]);

    act(() => {
      result.current.actions.begin(existing);
    });

    expect(result.current.state.retainedTextAttachmentParts).toEqual([
      { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
    ]);
  });

  it("ingests accepted files into pending state", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

    await act(async () => {
      await result.current.actions.ingest([fileItem("notes.md", "hello world")]);
    });

    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));
    expect(result.current.state.pendingTextFiles[0]).toMatchObject({ name: "notes.md", text: "hello world" });
  });

  it("removeRetained removes a retained part by identity", () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    const existing = message([
      { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
    ]);

    act(() => {
      result.current.actions.begin(existing);
    });
    act(() => {
      result.current.actions.removeRetained(tid(`id:${buildPartId("p1")}`));
    });

    expect(result.current.state.retainedTextAttachmentParts).toEqual([]);
  });

  it("removePending removes a pending file by clientId", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

    await act(async () => {
      await result.current.actions.ingest([fileItem("notes.md")]);
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));

    const clientId = result.current.state.pendingTextFiles[0]?.clientId;
    act(() => {
      if (clientId) result.current.actions.removePending(clientId);
    });

    expect(result.current.state.pendingTextFiles).toEqual([]);
  });

  it("buildTextAttachmentParts combines retained and pending into TextAttachmentPart[]", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    const existing = message([{ id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A" }]);

    act(() => {
      result.current.actions.begin(existing);
    });
    await act(async () => {
      await result.current.actions.ingest([fileItem("b.txt", "B")]);
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));

    const parts = result.current.actions.buildTextAttachmentParts();
    expect(parts.map((p) => p.filename)).toEqual(["a.md", "b.txt"]);
    expect(parts.map((p) => p.text)).toEqual(["A", "B"]);
  });

  it("accepts more than twenty attachments while the message remains under the byte limit", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

    await act(async () => {
      await result.current.actions.ingest(Array.from({ length: 21 }, (_, index) => fileItem(`${index}.txt`, "x")));
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(21));
    expect(result.current.state.canSave).toBe(true);
  });

  it("saveSucceeded clears pending files but keeps retained ones", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    const existing = message([{ id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A" }]);

    act(() => {
      result.current.actions.begin(existing);
    });
    await act(async () => {
      await result.current.actions.ingest([fileItem("b.txt", "B")]);
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));

    act(() => {
      result.current.actions.saveSucceeded();
    });

    expect(result.current.state.pendingTextFiles).toEqual([]);
    expect(result.current.state.retainedTextAttachmentParts).toHaveLength(1);
  });

  it("discard clears both retained and pending state", async () => {
    const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
    const existing = message([{ id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A" }]);

    act(() => {
      result.current.actions.begin(existing);
    });
    await act(async () => {
      await result.current.actions.ingest([fileItem("b.txt", "B")]);
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));

    act(() => {
      result.current.actions.discard();
    });

    expect(result.current.state.retainedTextAttachmentParts).toEqual([]);
    expect(result.current.state.pendingTextFiles).toEqual([]);
  });

  it("accepts a file exactly at messageMaxBytes without exceeding the limit", async () => {
    const { result } = renderHook(() =>
      useMessageEditTextAttachments({ limits: { ...LIMITS, messageMaxBytes: trustedByteSize(5) }, messageText: "" }),
    );

    await act(async () => {
      await result.current.actions.ingest([fileItem("a.txt", "12345")]);
    });
    await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));

    expect(result.current.state.exceedsLimit).toBe(false);
    expect(result.current.state.canSave).toBe(true);
  });

  describe("editRetained", () => {
    it("replaces the text of the retained part with the given identity, preserving id and filename", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let editResult: unknown;
      act(() => {
        editResult = result.current.actions.editRetained(tid(`id:${buildPartId("p1")}`), "hello, edited", "notes.md");
      });

      expect(editResult).toEqual({ ok: true, identity: tid(`id:${buildPartId("p1")}`) });
      expect(result.current.state.retainedTextAttachmentParts).toEqual([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello, edited" },
      ]);
    });

    it("does not affect other retained parts", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A" },
        { id: buildPartId("p2"), type: "text_attachment", filename: ta("b.md"), text: "B" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });
      act(() => {
        result.current.actions.editRetained(tid(`id:${buildPartId("p1")}`), "A edited", "a.md");
      });

      expect(result.current.state.retainedTextAttachmentParts).toEqual([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A edited" },
        { id: buildPartId("p2"), type: "text_attachment", filename: ta("b.md"), text: "B" },
      ]);
    });

    it("rejects an empty edit and leaves state unchanged", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let editResult: unknown;
      act(() => {
        editResult = result.current.actions.editRetained(tid(`id:${buildPartId("p1")}`), "   ", "notes.md");
      });

      expect(editResult).toEqual({ ok: false, reason: "empty_text" });
      expect(result.current.state.retainedTextAttachmentParts[0]?.text).toBe("hello");
    });

    it("rejects an edit exceeding the per-file size limit and leaves state unchanged", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let editResult: unknown;
      act(() => {
        editResult = result.current.actions.editRetained(
          tid(`id:${buildPartId("p1")}`),
          "x".repeat(LIMITS.messageMaxBytes + 1),
          "notes.md",
        );
      });

      expect(editResult).toEqual({ ok: false, reason: "total_size_limit" });
      expect(result.current.state.retainedTextAttachmentParts[0]?.text).toBe("hello");
    });

    it("rejects an edit that would exceed the total size limit alongside other attachments", () => {
      const { result } = renderHook(() =>
        useMessageEditTextAttachments({ limits: { ...LIMITS, messageMaxBytes: trustedByteSize(10) }, messageText: "" }),
      );
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("a.md"), text: "A" },
        { id: buildPartId("p2"), type: "text_attachment", filename: ta("b.md"), text: "B" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let editResult: unknown;
      act(() => {
        editResult = result.current.actions.editRetained(tid(`id:${buildPartId("p1")}`), "x".repeat(10), "a.md");
      });

      expect(editResult).toEqual({ ok: false, reason: "total_size_limit" });
      expect(result.current.state.retainedTextAttachmentParts[0]?.text).toBe("A");
    });

    it("returns attachment_not_found for an unknown identity", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

      const editResult = result.current.actions.editRetained(tid("id:missing"), "hello", "notes.md");

      expect(editResult).toEqual({ ok: false, reason: "attachment_not_found" });
    });

    it("rejects an empty filename and leaves state unchanged", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([
        { id: buildPartId("p1"), type: "text_attachment", filename: ta("notes.md"), text: "hello" },
      ]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let editResult: unknown;
      act(() => {
        editResult = result.current.actions.editRetained(tid(`id:${buildPartId("p1")}`), "hello", "   ");
      });

      expect(editResult).toEqual({ ok: false, reason: "empty_filename" });
      expect(result.current.state.retainedTextAttachmentParts[0]?.filename).toBe("notes.md");
    });

    it("returns an identity that shifts to the new filename for an id-less part, so a second save must use it", () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));
      const existing = message([{ type: "text_attachment", filename: ta("pasted-text.txt"), text: "hello" }]);

      act(() => {
        result.current.actions.begin(existing);
      });

      let firstResult: unknown;
      act(() => {
        firstResult = result.current.actions.editRetained(tid("filename:pasted-text.txt"), "hello", "renamed.txt");
      });
      expect(firstResult).toEqual({ ok: true, identity: tid("filename:renamed.txt") });

      // A stale identity (the pre-rename one) no longer resolves.
      let staleResult: unknown;
      act(() => {
        staleResult = result.current.actions.editRetained(
          tid("filename:pasted-text.txt"),
          "hello again",
          "renamed.txt",
        );
      });
      expect(staleResult).toEqual({ ok: false, reason: "attachment_not_found" });

      // The refreshed identity from the first save's result does resolve.
      let secondResult: unknown;
      act(() => {
        secondResult = result.current.actions.editRetained(tid("filename:renamed.txt"), "hello again", "renamed.txt");
      });
      expect(secondResult).toEqual({ ok: true, identity: tid("filename:renamed.txt") });
    });
  });

  describe("editPending", () => {
    it("replaces the text and filename of a pending file, keeping its client identity stable", async () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

      await act(async () => {
        await result.current.actions.ingest([fileItem("draft.txt", "hello")]);
      });
      await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));
      const clientId = result.current.state.pendingTextFiles[0]?.clientId;

      let editResult: unknown;
      act(() => {
        if (clientId) editResult = result.current.actions.editPending(clientId, "hello, edited", "renamed.txt");
      });

      expect(editResult).toEqual({ ok: true, identity: clientId });
      expect(result.current.state.pendingTextFiles[0]).toMatchObject({
        clientId,
        name: "renamed.txt",
        text: "hello, edited",
      });
    });

    it("rejects invalid pending edits and leaves state unchanged", async () => {
      const { result } = renderHook(() => useMessageEditTextAttachments({ limits: LIMITS, messageText: "" }));

      await act(async () => {
        await result.current.actions.ingest([fileItem("draft.txt", "hello")]);
      });
      await waitFor(() => expect(result.current.state.pendingTextFiles).toHaveLength(1));
      const clientId = result.current.state.pendingTextFiles[0]?.clientId;

      let editResult: unknown;
      act(() => {
        if (clientId) editResult = result.current.actions.editPending(clientId, "   ", "draft.txt");
      });

      expect(editResult).toEqual({ ok: false, reason: "empty_text" });
      expect(result.current.state.pendingTextFiles[0]).toMatchObject({ name: "draft.txt", text: "hello" });
    });
  });
});
