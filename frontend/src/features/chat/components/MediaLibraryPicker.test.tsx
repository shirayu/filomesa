import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MEDIA_SELECTION_REASON } from "@/features/chat/attachments/mediaSelection";
import { createMockMediaItem } from "@/test/mocks/media";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import type { MediaResponseItem } from "@/types/api/types.gen";
import { MediaLibraryPicker } from "./MediaLibraryPicker";

type MockVListProps = {
  children?: ReactNode | ((item: unknown, index: number) => ReactNode);
  data?: readonly unknown[];
  className?: string;
  "data-testid"?: string;
};

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: MockVListProps) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return <div {...props}>{renderedChildren}</div>;
  },
}));

const fetchNextPageMock = vi.hoisted(() => vi.fn());
const refetchMock = vi.hoisted(() => vi.fn());
const mediaInventory = vi.hoisted(
  (): {
    items: MediaResponseItem[];
    isLoading: boolean;
    error: Error | null;
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
  } => ({
    items: [],
    isLoading: false,
    error: null,
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
);

vi.mock("@/hooks/useUserMedia", () => ({
  useUserMedia: () => ({
    items: mediaInventory.items,
    isLoading: mediaInventory.isLoading,
    error: mediaInventory.error,
    fetchNextPage: fetchNextPageMock,
    hasNextPage: mediaInventory.hasNextPage,
    isFetchingNextPage: mediaInventory.isFetchingNextPage,
    refetch: refetchMock,
  }),
}));

beforeEach(() => {
  mediaInventory.items = [];
  mediaInventory.isLoading = false;
  mediaInventory.error = null;
  mediaInventory.hasNextPage = false;
  mediaInventory.isFetchingNextPage = false;
  fetchNextPageMock.mockReset();
  refetchMock.mockReset();
});

describe("MediaLibraryPicker admission", () => {
  it("uses the VList scroll owner while retaining item selection rows", () => {
    const first = createMockMediaItem({ display_name: "first.png" });
    const second = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-second"),
      display_name: "second.png",
    });
    mediaInventory.items = [first, second];

    render(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />);

    expect(screen.getByTestId("virtua-media-picker-scroll-owner")).toBeInTheDocument();
    expect(screen.getAllByTestId("virtua-media-picker-row")).toHaveLength(2);
    expect(screen.getByRole("button", { name: /first\.png/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /second\.png/ })).toBeEnabled();
  });

  it("renders selectable image/audio inventory and selects enabled rows", () => {
    const image = createMockMediaItem({ display_name: "allowed.png", preview_url: null });
    const audio = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-audio"),
      purpose: "audio",
      content_type: "audio/mpeg",
      display_name: "allowed.mp3",
    });
    mediaInventory.items = [image, audio];
    const onSelect = vi.fn();

    render(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={onSelect} />);

    const imageButton = screen.getByRole("button", { name: /allowed\.png/ });
    const audioButton = screen.getByRole("button", { name: /allowed\.mp3/ });
    expect(imageButton).toBeEnabled();
    expect(audioButton).toBeEnabled();
    expect(imageButton).toHaveTextContent("Image");
    expect(audioButton).toHaveTextContent("Audio");
    fireEvent.click(imageButton);
    fireEvent.click(audioButton);
    expect(onSelect).toHaveBeenNthCalledWith(1, image);
    expect(onSelect).toHaveBeenNthCalledWith(2, audio);
  });

  it("keeps unavailable inventory rows visible with typed reasons", () => {
    const temporary = createMockMediaItem({ display_name: "temporary.png", state: "temporary" });
    const document = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-document"),
      display_name: "document.pdf",
      purpose: "document",
      content_type: "application/pdf",
    });
    const missingType = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-missing"),
      display_name: "missing-type",
      content_type: null,
    });
    const unsupportedMime = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-unsupported"),
      display_name: "unsupported.gif",
      content_type: "image/gif",
    });
    const selected = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-selected"),
      display_name: "selected.png",
    });
    mediaInventory.items = [temporary, document, missingType, unsupportedMime, selected];

    render(
      <MediaLibraryPicker
        open
        onOpenChange={vi.fn()}
        selectedAssetIds={new Set([selected.media_asset_id])}
        onSelect={vi.fn()}
      />,
    );

    const temporaryButton = screen.getByRole("button", { name: /temporary\.png/ });
    expect(temporaryButton).toBeDisabled();
    expect(temporaryButton).toHaveTextContent("Temporary");
    expect(temporaryButton).toHaveTextContent("Unsupported");
    expect(temporaryButton).toHaveAttribute("title", expect.stringContaining("Only persistent media"));

    const documentButton = screen.getByRole("button", { name: /Document/ });
    expect(documentButton).toBeDisabled();
    expect(documentButton).toHaveTextContent("Unsupported");
    expect(documentButton).toHaveAttribute("title", expect.stringContaining("Documents cannot be attached"));

    const missingTypeButton = screen.getByRole("button", { name: /missing-type/ });
    expect(missingTypeButton).toHaveTextContent("Unsupported");
    expect(missingTypeButton).toHaveAttribute("title", expect.stringContaining("media type is missing"));

    const unsupportedMimeButton = screen.getByRole("button", { name: /unsupported\.gif/ });
    expect(unsupportedMimeButton).toHaveTextContent("Unsupported");
    expect(unsupportedMimeButton).toHaveAttribute("title", expect.stringContaining("format is not supported"));

    expect(screen.getByRole("button", { name: /selected\.png/ })).toHaveTextContent("Already attached");
  });

  it("shows context-dependent reasons and does not invoke onSelect for disabled rows", () => {
    const allowed = createMockMediaItem({ display_name: "allowed.png" });
    const rejected = createMockMediaItem({
      media_asset_id: buildMediaAssetId("media-asset-2"),
      display_name: "rejected.png",
    });
    mediaInventory.items = [allowed, rejected];
    const onSelect = vi.fn();

    render(
      <MediaLibraryPicker
        open
        onOpenChange={vi.fn()}
        selectedAssetIds={new Set()}
        onSelect={onSelect}
        getItemDisabledReason={(item) =>
          item.media_asset_id === rejected.media_asset_id ? MEDIA_SELECTION_REASON.MAX_COUNT : null
        }
      />,
    );

    const rejectedButton = screen.getByRole("button", { name: /rejected\.png/ });
    expect(rejectedButton).toBeDisabled();
    expect(rejectedButton).toHaveTextContent("Unsupported");
    expect(rejectedButton).toHaveAttribute("title", expect.stringContaining("attachment limit"));
    fireEvent.click(rejectedButton);
    fireEvent.click(screen.getByRole("button", { name: /allowed\.png/ }));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(allowed);
  });

  it("preserves previewless images and long display names", () => {
    const longName = "a".repeat(120);
    const item = createMockMediaItem({ display_name: longName, preview_url: null });
    mediaInventory.items = [item];

    render(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />);

    const button = screen.getByRole("button", { name: new RegExp(longName) });
    expect(button).toBeEnabled();
    expect(button).toHaveAttribute("title", longName);
  });

  it("keeps empty state only for an empty loaded inventory", () => {
    render(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />);

    expect(screen.getByText("No reusable images or audio are available.")).toBeInTheDocument();
  });

  it("preserves loading, error/retry, and Load more behavior", () => {
    mediaInventory.isLoading = true;
    const { rerender } = render(
      <MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading media");
    expect(screen.queryByText("No reusable images or audio are available.")).not.toBeInTheDocument();

    mediaInventory.isLoading = false;
    mediaInventory.error = new Error("network");
    rerender(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(refetchMock).toHaveBeenCalledOnce();

    mediaInventory.error = null;
    mediaInventory.items = [createMockMediaItem()];
    mediaInventory.hasNextPage = true;
    rerender(<MediaLibraryPicker open onOpenChange={vi.fn()} selectedAssetIds={new Set()} onSelect={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(fetchNextPageMock).toHaveBeenCalledOnce();
  });
});
