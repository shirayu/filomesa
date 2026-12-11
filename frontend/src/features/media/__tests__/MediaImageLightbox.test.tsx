import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { MediaImageLightbox } from "@/features/media/components/MediaImageLightbox";
import { createMockMediaItem } from "@/test/mocks/media";
import type { MediaResponseItem } from "@/types/api/types.gen";

const renderWithProvider = (ui: ReactElement) => render(<ModalActivityProvider>{ui}</ModalActivityProvider>);

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

function makeItem(overrides: Partial<MediaResponseItem> = {}): MediaResponseItem {
  return createMockMediaItem({
    status: "in_use",
    display_name: "photo.jpg",
    content_type: "image/avif",
    preview_url: "/preview",
    download_url: "/download",
    image_properties: { width: 100, height: 80 },
    ...overrides,
  });
}

describe("MediaImageLightbox", () => {
  it("renders nothing when item is null", () => {
    renderWithProvider(<MediaImageLightbox item={null} onOpenChange={vi.fn()} />);

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows the original (download url) image with an accessible dialog label", () => {
    renderWithProvider(<MediaImageLightbox item={makeItem()} onOpenChange={vi.fn()} />);

    const img = screen.getByRole("img", { name: "photo.jpg" });
    expect(img).toHaveAttribute("src", "/download");
    expect(screen.getByRole("dialog", { name: "photo.jpg" })).toBeInTheDocument();
  });

  it("falls back to the preview url when the download url is empty", () => {
    renderWithProvider(<MediaImageLightbox item={makeItem({ download_url: "" })} onOpenChange={vi.fn()} />);

    expect(screen.getByRole("img", { name: "photo.jpg" })).toHaveAttribute("src", "/preview");
  });

  it("shows a fallback icon when neither download nor preview url is available", () => {
    renderWithProvider(
      <MediaImageLightbox item={makeItem({ preview_url: null, download_url: "" })} onOpenChange={vi.fn()} />,
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("renders an audio player for audio media", () => {
    renderWithProvider(
      <MediaImageLightbox
        item={makeItem({ purpose: "audio", content_type: "audio/mpeg", audio_properties: { duration_seconds: 12 } })}
        onOpenChange={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("media.preview.audioLabel")).toHaveAttribute("src", "/download");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("calls onOpenChange when closed via Escape", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderWithProvider(<MediaImageLightbox item={makeItem()} onOpenChange={onOpenChange} />);

    await user.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("calls onOpenChange when the close button is clicked", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    renderWithProvider(<MediaImageLightbox item={makeItem()} onOpenChange={onOpenChange} />);

    await user.click(screen.getByRole("button", { name: "common.actions.close" }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
