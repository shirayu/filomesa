import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  type ActiveTextAttachmentEditor,
  useInlineTextAttachmentEditorSwitch,
} from "./useInlineTextAttachmentEditorSwitch";

const editor = (key: string): ActiveTextAttachmentEditor => ({
  key,
  item: { filename: `${key}.md`, text: key },
  onSave: vi.fn(),
});

describe("useInlineTextAttachmentEditorSwitch", () => {
  it("toggles a clean active editor closed when the same attachment is requested again", () => {
    const onDirtyChange = vi.fn();
    const first = editor("first");
    const { result } = renderHook(() => useInlineTextAttachmentEditorSwitch(onDirtyChange));

    act(() => result.current.requestOpenEditor(first));
    expect(result.current.activeEditor).toBe(first);

    act(() => result.current.requestOpenEditor(first));

    expect(result.current.activeEditor).toBeNull();
    expect(result.current.isDiscardDialogOpen).toBe(false);
    expect(onDirtyChange).toHaveBeenLastCalledWith(false);
  });

  it("requires discard confirmation before closing a dirty editor from the same attachment", () => {
    const onDirtyChange = vi.fn();
    const first = editor("first");
    const { result } = renderHook(() => useInlineTextAttachmentEditorSwitch(onDirtyChange));

    act(() => result.current.requestOpenEditor(first));
    act(() => result.current.setDirty(true));
    act(() => result.current.requestOpenEditor(first));

    expect(result.current.activeEditor).toBe(first);
    expect(result.current.isDiscardDialogOpen).toBe(true);
    expect(onDirtyChange).toHaveBeenLastCalledWith(true);

    act(() => result.current.confirmDiscard());

    expect(result.current.activeEditor).toBeNull();
    expect(result.current.isDiscardDialogOpen).toBe(false);
    expect(onDirtyChange).toHaveBeenLastCalledWith(false);
  });

  it("keeps a dirty editor active until discard is confirmed, then switches to the pending editor", () => {
    const onDirtyChange = vi.fn();
    const first = editor("first");
    const second = editor("second");
    const { result } = renderHook(() => useInlineTextAttachmentEditorSwitch(onDirtyChange));

    act(() => result.current.requestOpenEditor(first));
    act(() => result.current.setDirty(true));
    act(() => result.current.requestOpenEditor(second));

    expect(result.current.activeEditor).toBe(first);
    expect(result.current.isDiscardDialogOpen).toBe(true);

    act(() => result.current.confirmDiscard());

    expect(result.current.activeEditor).toBe(second);
    expect(result.current.isDiscardDialogOpen).toBe(false);
    expect(onDirtyChange).toHaveBeenLastCalledWith(false);
  });
});
