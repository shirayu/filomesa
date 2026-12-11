import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createMockMediaItem } from "@/test/mocks/media";
import { buildByteSize, buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { useMessageEditingLibraryAttachments } from "./useMessageEditingLibraryAttachments";

const createEmptyImageState = () => ({
  retainedImageParts: [],
  pendingImages: [],
  isUploading: false,
  knownTotalBytes: buildByteSize(0),
  exceedsLimit: false,
  canSave: true,
});

const createEmptyAudioState = () => ({
  retainedAudioParts: [],
  pendingAudios: [],
  isUploading: false,
  knownTotalBytes: buildByteSize(0),
  exceedsLimit: false,
  canSave: true,
});

describe("useMessageEditingLibraryAttachments admission", () => {
  it("keeps inline-editor duplicate and model admission reasons aligned with add", () => {
    const image = createMockMediaItem({ media_asset_id: buildMediaAssetId("inline-image") });
    const { result } = renderHook(() =>
      useMessageEditingLibraryAttachments({
        imageState: createEmptyImageState(),
        audioState: createEmptyAudioState(),
        setAttachmentOrder: vi.fn(),
        imageAttachDisabled: false,
        audioAttachDisabled: false,
      }),
    );

    expect(result.current.getLibraryAttachmentDisabledReason(image)).toBeNull();
    act(() => expect(result.current.addLibraryAttachment(image)).toBe(true));
    expect(result.current.getLibraryAttachmentDisabledReason(image)).toBe("already_attached");
    act(() => expect(result.current.addLibraryAttachment(image)).toBe(false));
  });

  it("exposes model capability rejection without weakening the final add guard", () => {
    const audio = createMockMediaItem({
      media_asset_id: buildMediaAssetId("inline-audio"),
      purpose: "audio",
      content_type: "audio/mpeg",
    });
    const { result } = renderHook(() =>
      useMessageEditingLibraryAttachments({
        imageState: createEmptyImageState(),
        audioState: createEmptyAudioState(),
        setAttachmentOrder: vi.fn(),
        imageAttachDisabled: false,
        audioAttachDisabled: true,
      }),
    );

    expect(result.current.getLibraryAttachmentDisabledReason(audio)).toBe("model_unsupported");
    act(() => expect(result.current.addLibraryAttachment(audio)).toBe(false));
  });

  it("keeps an inventory display-name fallback out of the optimistic edit part", () => {
    const image = createMockMediaItem({
      media_asset_id: buildMediaAssetId("inline-image-without-filename"),
      display_name: "inline-image-without-filename",
      original_filename: null,
    });
    const { result } = renderHook(() =>
      useMessageEditingLibraryAttachments({
        imageState: createEmptyImageState(),
        audioState: createEmptyAudioState(),
        setAttachmentOrder: vi.fn(),
        imageAttachDisabled: false,
        audioAttachDisabled: false,
      }),
    );

    act(() => expect(result.current.addLibraryAttachment(image)).toBe(true));

    expect(result.current.libraryAttachments[0]?.name).toBe("inline-image-without-filename");
    expect(result.current.libraryAttachments[0]?.part.filename).toBeNull();
  });
});
