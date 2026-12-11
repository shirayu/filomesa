import { fireEvent, render as renderWithoutProviders, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { buildByteSize, buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { ImagePartResponse } from "@/types/api/types.gen";
import { ImagePartRenderer } from "./ImagePartRenderer";

const render = (ui: ReactElement) => renderWithoutProviders(<ModalActivityProvider>{ui}</ModalActivityProvider>);

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const imagePart = (overrides: Partial<ImagePartResponse> = {}): ImagePartResponse => ({
  id: buildPartId("part-1"),
  type: "image",
  media_type: "image/jpeg",
  media_asset_id: buildMediaAssetId("test-asset-id"),
  filename: null,
  original_size_bytes: null,
  display_url: "/api/media/assets/test-asset-id/content?representation=display",
  full_url: "/api/media/assets/test-asset-id/content?representation=full",
  download_url: "/api/media/assets/test-asset-id/content?representation=download",
  ...overrides,
});

describe("ImagePartRenderer", () => {
  it("shows the filename when the API provides one", () => {
    render(<ImagePartRenderer part={imagePart({ filename: "photo.jpg" })} />);

    expect(screen.getByText("photo.jpg")).toHaveClass("opacity-0", "group-hover:opacity-100", "break-all");
    expect(screen.getByText("photo.jpg")).not.toHaveClass("truncate", "max-h-0");
  });

  it("keeps the filename visible for edit previews", () => {
    render(<ImagePartRenderer part={imagePart({ filename: "photo.jpg" })} filenameVisibility="always" />);

    expect(screen.getByText("photo.jpg")).toBeVisible();
    expect(screen.getByText("photo.jpg")).toHaveClass("break-all");
    expect(screen.getByText("photo.jpg")).not.toHaveClass("truncate", "max-h-0");
  });

  it("uses only API-provided representation URLs", () => {
    render(<ImagePartRenderer part={imagePart()} />);
    expect(screen.getByRole("img", { name: "chat.attachment.imageAlt" })).toHaveAttribute(
      "src",
      "/api/media/assets/test-asset-id/content?representation=display",
    );
    expect(screen.getByRole("link", { name: "chat.attachment.zoomImage" })).toHaveAttribute(
      "href",
      "/api/media/assets/test-asset-id/content?representation=full",
    );
  });

  it("shows a placeholder after display content fails", () => {
    render(<ImagePartRenderer part={imagePart({ filename: "photo.jpg" })} />);
    fireEvent.error(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));
    expect(screen.getByRole("img", { name: "chat.attachment.imageUnavailable" })).toBeInTheDocument();
    expect(screen.getByText("photo.jpg")).toBeInTheDocument();
  });

  it("opens full representation in the lightbox", () => {
    render(<ImagePartRenderer part={imagePart()} />);
    fireEvent.click(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));
    const images = screen.getAllByRole("img", { name: "chat.attachment.imageAlt" });
    expect(images[1]).toHaveAttribute("src", "/api/media/assets/test-asset-id/content?representation=full");
  });

  it("renders correctly with ImagePart built locally from useImageAttachment (e.g. in temp chat)", () => {
    const localPart = {
      id: buildPartId("part-local"),
      type: "image" as const,
      media_type: "image/avif",
      media_asset_id: buildMediaAssetId("local-asset-id"),
      quality_hint: "auto" as const,
      original_size_bytes: buildByteSize(512),
      display_url: "/api/media/assets/local-asset-id/content?representation=display",
      full_url: "/api/media/assets/local-asset-id/content?representation=full",
      download_url: "/api/media/assets/local-asset-id/content?representation=download",
    };
    render(<ImagePartRenderer part={localPart} />);
    expect(screen.getByRole("img", { name: "chat.attachment.imageAlt" })).toHaveAttribute(
      "src",
      "/api/media/assets/local-asset-id/content?representation=display",
    );
    expect(screen.queryByRole("img", { name: "chat.attachment.imageUnavailable" })).not.toBeInTheDocument();
  });

  it("shows the fallback for a defensive URL-less image part", () => {
    render(
      <ImagePartRenderer
        part={{
          id: buildPartId("part-local"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("local-asset-id"),
        }}
      />,
    );

    expect(screen.getByRole("img", { name: "chat.attachment.imageUnavailable" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "chat.attachment.imageAlt" })).not.toBeInTheDocument();
  });

  it("closes lightbox on Escape key and stops event propagation in dialog", () => {
    const parentClick = vi.fn();
    const parentPointerDown = vi.fn();
    const parentPointerUp = vi.fn();
    render(
      /* biome-ignore lint/a11y/noStaticElementInteractions: test container */
      /* biome-ignore lint/a11y/useKeyWithClickEvents: test container */
      <div onClick={parentClick} onPointerDown={parentPointerDown} onPointerUp={parentPointerUp}>
        <ImagePartRenderer part={imagePart()} />
      </div>,
    );

    // Open lightbox
    fireEvent.click(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();

    // Keydown pointerdown/pointerup propagation check inside dialog
    fireEvent.pointerDown(dialog);
    fireEvent.pointerUp(dialog);
    expect(parentPointerDown).not.toHaveBeenCalled();
    expect(parentPointerUp).not.toHaveBeenCalled();

    // Escape key press
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes lightbox on backdrop click but not on image click", () => {
    render(<ImagePartRenderer part={imagePart()} />);

    // Open lightbox
    fireEvent.click(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));
    const dialog = screen.getByRole("dialog");

    // Click on image inside dialog (should NOT close)
    const images = screen.getAllByRole("img", { name: "chat.attachment.imageAlt" });
    const lightboxImage = images[1]; // Index 1 is the one inside lightbox portal
    fireEvent.click(lightboxImage);
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    // Click on backdrop (dialog itself) (should close)
    fireEvent.click(dialog);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes lightbox on close button click and stops propagation", () => {
    const parentClick = vi.fn();
    const parentPointerDown = vi.fn();
    const parentPointerUp = vi.fn();
    render(
      /* biome-ignore lint/a11y/noStaticElementInteractions: test container */
      /* biome-ignore lint/a11y/useKeyWithClickEvents: test container */
      <div onClick={parentClick} onPointerDown={parentPointerDown} onPointerUp={parentPointerUp}>
        <ImagePartRenderer part={imagePart()} />
      </div>,
    );

    // Open lightbox
    fireEvent.click(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));

    // Clear the call count from the initial open click
    parentClick.mockClear();
    parentPointerDown.mockClear();
    parentPointerUp.mockClear();

    const closeButton = screen.getByRole("button", { name: "chat.attachment.closeLightbox" });

    // Pointer events on close button should stop propagation
    fireEvent.pointerDown(closeButton);
    fireEvent.pointerUp(closeButton);
    expect(parentPointerDown).not.toHaveBeenCalled();
    expect(parentPointerUp).not.toHaveBeenCalled();

    // Click close button
    fireEvent.click(closeButton);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(parentClick).not.toHaveBeenCalled();
  });

  it("hides image in lightbox on lightbox image loading failure", () => {
    render(<ImagePartRenderer part={imagePart()} />);

    // Open lightbox
    fireEvent.click(screen.getByRole("img", { name: "chat.attachment.imageAlt" }));
    const images = screen.getAllByRole("img", { name: "chat.attachment.imageAlt" });
    const lightboxImage = images[1];

    // Trigger error on lightbox image
    fireEvent.error(lightboxImage);

    // Lightbox should still be open, but the image should be removed from DOM
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    const currentImages = screen.getAllByRole("img", { name: "chat.attachment.imageAlt" });
    expect(currentImages).toHaveLength(1); // Only the thumbnail image remains
  });
});
