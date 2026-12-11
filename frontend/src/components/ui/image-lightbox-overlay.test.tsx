import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ImageLightboxOverlay } from "./image-lightbox-overlay";

describe("ImageLightboxOverlay", () => {
  it("renders the image with the given alt text", () => {
    render(
      <ImageLightboxOverlay
        imageUrl="/image.jpg"
        imageAlt="An image"
        dialogLabel="Image view"
        closeLabel="Close"
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByRole("img", { name: "An image" })).toHaveAttribute("src", "/image.jpg");
    expect(screen.getByRole("dialog", { name: "Image view" })).toBeInTheDocument();
  });

  it("renders the fallback when imageUrl is null", () => {
    render(
      <ImageLightboxOverlay
        imageUrl={null}
        imageAlt="An image"
        dialogLabel="Image view"
        closeLabel="Close"
        onClose={vi.fn()}
        fallback={<span>fallback content</span>}
      />,
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("fallback content")).toBeInTheDocument();
  });

  it("calls onClose on Escape key", () => {
    const onClose = vi.fn();
    render(
      <ImageLightboxOverlay
        imageUrl="/image.jpg"
        imageAlt="An image"
        dialogLabel="Image view"
        closeLabel="Close"
        onClose={onClose}
      />,
    );

    fireEvent.keyDown(window, { key: "Escape" });

    expect(onClose).toHaveBeenCalled();
  });

  it("calls onClose when the close button is clicked and stops propagation", () => {
    const onClose = vi.fn();
    const parentClick = vi.fn();
    render(
      // biome-ignore lint/a11y/noStaticElementInteractions: test container
      // biome-ignore lint/a11y/useKeyWithClickEvents: test container
      <div onClick={parentClick}>
        <ImageLightboxOverlay
          imageUrl="/image.jpg"
          imageAlt="An image"
          dialogLabel="Image view"
          closeLabel="Close"
          onClose={onClose}
        />
      </div>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Close" }));

    expect(onClose).toHaveBeenCalled();
    expect(parentClick).not.toHaveBeenCalled();
  });

  it("calls onClose on backdrop click but not on image click", () => {
    const onClose = vi.fn();
    render(
      <ImageLightboxOverlay
        imageUrl="/image.jpg"
        imageAlt="An image"
        dialogLabel="Image view"
        closeLabel="Close"
        onClose={onClose}
      />,
    );

    fireEvent.click(screen.getByRole("img", { name: "An image" }));
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("dialog"));
    expect(onClose).toHaveBeenCalled();
  });

  it("calls onImageError when the image fails to load", () => {
    const onImageError = vi.fn();
    render(
      <ImageLightboxOverlay
        imageUrl="/image.jpg"
        imageAlt="An image"
        dialogLabel="Image view"
        closeLabel="Close"
        onClose={vi.fn()}
        onImageError={onImageError}
      />,
    );

    fireEvent.error(screen.getByRole("img", { name: "An image" }));

    expect(onImageError).toHaveBeenCalled();
  });
});
