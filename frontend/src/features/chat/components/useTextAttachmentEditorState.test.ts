import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { trustedTextAttachmentIdentity } from "@/types/semantic-types.gen";
import { useTextAttachmentEditorState } from "./useTextAttachmentEditorState";

const item = { filename: "notes.md", text: "hello world" };

describe("useTextAttachmentEditorState", () => {
  it("initializes draft state from the item and infers syntax from the filename", () => {
    const onSave = vi.fn();
    const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

    expect(result.current.draftText).toBe("hello world");
    expect(result.current.draftFilename).toBe("notes.md");
    expect(result.current.syntax).toBe("markdown");
    expect(result.current.isExpanded).toBe(false);
    expect(result.current.isDirty).toBe(false);
    expect(result.current.errorReason).toBeNull();
  });

  describe("isDirty", () => {
    it("is true once draftText differs from item.text", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setDraftText("hello world, edited"));

      expect(result.current.isDirty).toBe(true);
    });

    it("is true once draftFilename differs from item.filename", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setDraftFilename("renamed.md"));

      expect(result.current.isDirty).toBe(true);
    });

    it("is false when the draft matches the original text and filename exactly", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setDraftText("hello world, edited"));
      act(() => result.current.setDraftText("hello world"));

      expect(result.current.isDirty).toBe(false);
    });

    it("is not affected by a syntax-only change", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setSyntax("python"));

      expect(result.current.isDirty).toBe(false);
    });
  });

  describe("requestClose", () => {
    it("returns needsConfirmation: false when the draft is unchanged", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      expect(result.current.requestClose()).toEqual({ needsConfirmation: false });
    });

    it("returns needsConfirmation: true when the draft text is dirty", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setDraftText("edited"));

      expect(result.current.requestClose()).toEqual({ needsConfirmation: true });
    });

    it("returns needsConfirmation: true when only the filename is dirty", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => result.current.setDraftFilename("renamed.md"));

      expect(result.current.requestClose()).toEqual({ needsConfirmation: true });
    });
  });

  describe("resetDraft", () => {
    it("restores draftText/draftFilename to the item's values and clears the error", () => {
      const onSave = vi.fn((): SaveResult => ({ ok: false, reason: "empty_text" }));
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      act(() => {
        result.current.setDraftText("edited");
        result.current.setDraftFilename("renamed.md");
      });
      act(() => {
        result.current.save();
      });
      expect(result.current.errorReason).toBe("empty_text");

      act(() => result.current.resetDraft());

      expect(result.current.draftText).toBe("hello world");
      expect(result.current.draftFilename).toBe("notes.md");
      expect(result.current.errorReason).toBeNull();
      expect(result.current.isDirty).toBe(false);
    });
  });

  describe("save", () => {
    it("calls onSave with the current draft text and filename", () => {
      const onSave = vi.fn((): SaveResult => ({ ok: true, identity: trustedTextAttachmentIdentity("id:1") }));
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      act(() => {
        result.current.setDraftText("edited body");
        result.current.setDraftFilename("renamed.md");
      });
      act(() => {
        result.current.save();
      });

      expect(onSave).toHaveBeenCalledWith("edited body", "renamed.md");
    });

    it("sets errorReason on rejection and returns the SaveResult", () => {
      const onSave = vi.fn((): SaveResult => ({ ok: false, reason: "total_size_limit" }));
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      let saveResult: SaveResult | undefined;
      act(() => {
        saveResult = result.current.save();
      });

      expect(saveResult).toEqual({ ok: false, reason: "total_size_limit" });
      expect(result.current.errorReason).toBe("total_size_limit");
    });

    it("clears a previous errorReason on a successful save", () => {
      let shouldFail = true;
      const onSave = vi.fn(
        (): SaveResult =>
          shouldFail
            ? { ok: false, reason: "empty_text" }
            : { ok: true, identity: trustedTextAttachmentIdentity("id:1") },
      );
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      act(() => {
        result.current.save();
      });
      expect(result.current.errorReason).toBe("empty_text");

      shouldFail = false;
      act(() => {
        result.current.save();
      });

      expect(result.current.errorReason).toBeNull();
    });

    it("clears an existing error as soon as the draft text changes again", () => {
      const onSave = vi.fn((): SaveResult => ({ ok: false, reason: "empty_text" }));
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      act(() => result.current.save());
      expect(result.current.errorReason).toBe("empty_text");

      act(() => result.current.setDraftText("new text"));

      expect(result.current.errorReason).toBeNull();
    });

    it("clears an existing error as soon as the draft filename changes again", () => {
      const onSave = vi.fn((): SaveResult => ({ ok: false, reason: "empty_filename" }));
      const { result } = renderHook(() => useTextAttachmentEditorState(item, onSave));

      act(() => result.current.save());
      expect(result.current.errorReason).toBe("empty_filename");

      act(() => result.current.setDraftFilename("new-name.md"));

      expect(result.current.errorReason).toBeNull();
    });
  });

  describe("isExpanded toggle", () => {
    it("preserves draft state across an isExpanded toggle", () => {
      const { result } = renderHook(() => useTextAttachmentEditorState(item, vi.fn()));

      act(() => {
        result.current.setDraftText("edited body");
        result.current.setDraftFilename("renamed.md");
        result.current.setSyntax("python");
      });

      act(() => result.current.setIsExpanded(true));
      expect(result.current.isExpanded).toBe(true);
      expect(result.current.draftText).toBe("edited body");
      expect(result.current.draftFilename).toBe("renamed.md");
      expect(result.current.syntax).toBe("python");

      act(() => result.current.setIsExpanded(false));
      expect(result.current.isExpanded).toBe(false);
      expect(result.current.draftText).toBe("edited body");
      expect(result.current.draftFilename).toBe("renamed.md");
      expect(result.current.syntax).toBe("python");
    });
  });
});
