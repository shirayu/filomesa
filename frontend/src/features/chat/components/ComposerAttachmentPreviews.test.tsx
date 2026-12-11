import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments";
import type { AttachedImage } from "@/features/chat/hooks/useImageAttachment.types";
import { buildByteSize, buildClientAttachmentId } from "@/test/utils/semantic-type-builders";
import { ComposerAttachmentPreviews } from "./ComposerAttachmentPreviews";

const buildImage = (label: string): AttachedImage => ({
  clientId: buildClientAttachmentId(label),
  name: `${label}.png`,
  previewUrl: `blob:${label}`,
  blob: new Blob(),
  originalSizeBytes: buildByteSize(1),
  mimeType: "image/png",
  contentType: "image/avif",
  pendingKey: null,
  uploadId: null,
  expiresAt: null,
  state: "uploaded",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
});

const buildOrderedImages = (labels: string[]): ComposerAttachment[] =>
  labels.map((label) => {
    const item = buildImage(label);
    return { kind: "image" as const, clientId: item.clientId, item };
  });

const noop = () => undefined;

const baseHandlers = {
  audio: { onRemove: noop, onRetry: noop },
  images: { onRemove: vi.fn(), onRetry: noop },
  text: {
    onRemove: noop,
    onRestore: noop,
    onEdit: () => ({ ok: true as const, identity: buildClientAttachmentId("x") }),
  },
  existing: { onRemove: noop },
};

/** jsdom implements neither pointer capture nor elementsFromPoint; both are required by the
 * component's Pointer Events drag implementation. */
const installPointerCaptureStubs = () => {
  const captured = new Map<Element, Set<number>>();
  Element.prototype.setPointerCapture = function setPointerCapture(pointerId: number) {
    if (!captured.has(this)) captured.set(this, new Set());
    captured.get(this)?.add(pointerId);
  };
  Element.prototype.hasPointerCapture = function hasPointerCapture(pointerId: number) {
    return captured.get(this)?.has(pointerId) ?? false;
  };
  Element.prototype.releasePointerCapture = function releasePointerCapture(pointerId: number) {
    captured.get(this)?.delete(pointerId);
  };
};

const stubElementsFromPoint = (targets: Element[]) => {
  document.elementsFromPoint = vi.fn(() => targets);
};

describe("ComposerAttachmentPreviews reorder", () => {
  beforeEach(() => {
    installPointerCaptureStubs();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("touch pointer drag and keyboard grab+arrow produce the same resulting order", () => {
    const orderedItems = buildOrderedImages(["a", "b", "c"]);

    const onReorderTouch = vi.fn();
    const { unmount } = render(
      <ComposerAttachmentPreviews {...baseHandlers} orderedItems={orderedItems} onReorder={onReorderTouch} />,
    );

    const fromHandle = screen.getByRole("button", { name: "Reorder attachment 1" });
    const targetItem = document.querySelector("[data-composer-attachment-index='2']");
    if (!targetItem) throw new Error("expected a third attachment item");
    stubElementsFromPoint([targetItem]);

    fireEvent.pointerDown(fromHandle, { pointerId: 1, clientX: 0, clientY: 0 });
    fireEvent.pointerMove(fromHandle, { pointerId: 1, clientX: 500, clientY: 0 });
    fireEvent.pointerUp(fromHandle, { pointerId: 1, clientX: 500, clientY: 0 });

    expect(onReorderTouch).toHaveBeenCalledWith(0, 2);
    unmount();

    const onReorderKeyboard = vi.fn();
    render(<ComposerAttachmentPreviews {...baseHandlers} orderedItems={orderedItems} onReorder={onReorderKeyboard} />);
    const keyboardHandle = screen.getByRole("button", { name: "Reorder attachment 1" });
    keyboardHandle.focus();
    fireEvent.keyDown(keyboardHandle, { key: " " });
    fireEvent.keyDown(keyboardHandle, { key: "ArrowDown" });
    fireEvent.keyDown(keyboardHandle, { key: "ArrowDown" });

    expect(onReorderKeyboard.mock.calls).toEqual([
      [0, 1],
      [1, 2],
    ]);
  });

  it("does not start a drag when the remove button on an item is activated", () => {
    const orderedItems = buildOrderedImages(["a", "b"]);
    const onReorder = vi.fn();
    render(<ComposerAttachmentPreviews {...baseHandlers} orderedItems={orderedItems} onReorder={onReorder} />);

    const removeButton = screen.getByRole("button", { name: /^Remove a\.png$/ });
    fireEvent.click(removeButton);

    expect(baseHandlers.images.onRemove).toHaveBeenCalledWith(orderedItems[0]?.clientId);
    expect(onReorder).not.toHaveBeenCalled();
    const handle = screen.getByRole("button", { name: "Reorder attachment 1" });
    expect(handle).toHaveAttribute("aria-grabbed", "false");
  });

  it("scopes touch-action: none to the drag handle only, not the item body", () => {
    const orderedItems = buildOrderedImages(["a"]);
    render(<ComposerAttachmentPreviews {...baseHandlers} orderedItems={orderedItems} onReorder={vi.fn()} />);

    const handle = screen.getByRole("button", { name: "Reorder attachment 1" });
    expect(handle.className).toContain("touch-none");
    const item = document.querySelector("[data-composer-attachment-index='0']");
    expect(item?.className).not.toContain("touch-none");
  });
});
