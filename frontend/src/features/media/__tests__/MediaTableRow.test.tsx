/**
 * My Media UI tests.
 * - in-use (healthy) media delete button is disabled with tooltip
 * - pending media shows delete action (not disabled)
 * - orphaned_storage media shows delete action (not disabled)
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Table, TableBody } from "@/components/ui/table";
import { TooltipProvider } from "@/components/ui/tooltip";
import { MediaTableRow } from "@/features/media/components/MediaTableRow";
import { createMockMediaItem, createMockMediaVariant } from "@/test/mocks/media";
import { buildByteSize } from "@/test/utils/semantic-type-builders";
import type { MediaResponseItem } from "@/types/api/types.gen";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => {
      if (options && Object.keys(options).length > 0) return `${key}:${JSON.stringify(options)}`;
      return key;
    },
  }),
}));

vi.mock("@/components/ui/media-expiration-timer", () => ({
  MediaExpirationTimer: ({ expiresAt }: { expiresAt: string }) => <span data-testid="timer">{expiresAt}</span>,
}));

function makeItem(status: MediaResponseItem["status"]): MediaResponseItem {
  return createMockMediaItem({
    status,
    state: status === "temporary" ? "temporary" : "persistent",
    display_name: "photo.jpg",
    content_type: "image/jpeg",
    expires_at: status === "temporary" ? new Date(Date.now() + 600 * 1000).toISOString() : null,
    preview_url: "/api/media/assets/id/content?representation=preview",
    download_url: "/api/media/assets/id/content?representation=download",
    referenced_session_count: status === "in_use" ? 2 : 0,
    image_properties: null,
  });
}

function renderRow(
  item: MediaResponseItem,
  overrides: {
    onDelete?: (item: MediaResponseItem) => void;
    onPreview?: (item: MediaResponseItem) => void;
    onDownload?: (item: MediaResponseItem) => void;
    onViewReferences?: (item: MediaResponseItem) => void;
  } = {},
) {
  return render(
    <TooltipProvider>
      <Table>
        <TableBody>
          <MediaTableRow
            item={item}
            formatDisplay={(v) => v}
            onPreview={overrides.onPreview ?? vi.fn()}
            onDownload={overrides.onDownload ?? vi.fn()}
            onDelete={overrides.onDelete ?? vi.fn()}
            onViewReferences={overrides.onViewReferences ?? vi.fn()}
          />
        </TableBody>
      </Table>
    </TooltipProvider>,
  );
}

it("opens the lightbox preview from the thumbnail for vision items", async () => {
  const user = userEvent.setup();
  const onPreview = vi.fn();
  const item = makeItem("in_use");

  renderRow(item, { onPreview });

  await user.click(screen.getByRole("button", { name: 'media.thumbnail.preview:{"name":"photo.jpg"}' }));

  expect(onPreview).toHaveBeenCalledWith(item);
  expect(screen.getByRole("button", { name: 'media.thumbnail.preview:{"name":"photo.jpg"}' })).toHaveClass(
    "hover:scale-105",
    "hover:ring-2",
  );
});

it("opens the audio preview from the thumbnail for audio items", async () => {
  const user = userEvent.setup();
  const onPreview = vi.fn();
  const item = makeItem("in_use");
  item.purpose = "audio";
  item.content_type = "audio/mpeg";

  renderRow(item, { onPreview });

  await user.click(screen.getByRole("button", { name: 'media.thumbnail.play:{"name":"photo.jpg"}' }));

  expect(onPreview).toHaveBeenCalledWith(item);
});

it("uses a play affordance for audio thumbnails", () => {
  const item = { ...makeItem("in_use"), purpose: "audio" as const };
  renderRow(item);

  expect(screen.getByRole("button", { name: /media\.thumbnail\.play/i })).toBeInTheDocument();
});

it("shows the in-use count on the status badge", () => {
  renderRow(makeItem("in_use"));

  expect(screen.getByText('media.status.inUseWithCount:{"count":2}')).toBeInTheDocument();
});

it("opens references when the in-use status badge is clicked", async () => {
  const user = userEvent.setup();
  const onViewReferences = vi.fn();
  const item = makeItem("in_use");
  renderRow(item, { onViewReferences });

  const badge = screen.getByRole("button", { name: /media\.actions\.viewReferencesLabel/i });
  await user.click(badge);

  expect(onViewReferences).toHaveBeenCalledWith(item);
});

it("does not make the status badge clickable when there are no references", () => {
  renderRow(makeItem("unreferenced"));

  expect(screen.queryByRole("button", { name: /media\.actions\.viewReferencesLabel/i })).not.toBeInTheDocument();
});

it("lets the name column use available table space", () => {
  renderRow(makeItem("in_use"));

  const name = screen.getByText("photo.jpg");
  expect(name.closest("td")).toHaveClass("min-w-0");
  expect(name.closest("td")).toHaveClass("max-w-[18rem]");
});

describe("MediaTableRow size column", () => {
  it("shows only the total stored size in the cell", () => {
    const item = makeItem("in_use");
    item.stored_size_bytes = createMockMediaItem().stored_size_bytes;
    renderRow(item);

    expect(screen.getByText("1 KiB")).toBeInTheDocument();
    expect(screen.queryByText(/Logical/i)).not.toBeInTheDocument();
  });

  it("shows the original upload size and per-variant sizes from an accessible trigger", async () => {
    const user = userEvent.setup();
    const item = makeItem("in_use");
    item.source_size_bytes = buildByteSize(2048);
    item.stored_size_bytes = createMockMediaItem().stored_size_bytes;
    item.variants = [
      createMockMediaVariant({
        kind: "original",
        content_type: "image/avif",
        size_bytes: buildByteSize(900),
      }),
      createMockMediaVariant({
        kind: "thumbnail",
        content_type: "image/avif",
        size_bytes: buildByteSize(100),
      }),
    ];
    renderRow(item);

    await user.click(screen.getByRole("button", { name: /media\.actions\.viewSizeDetails/i }));

    expect(await screen.findByText("media.details.sizeTitle")).toBeInTheDocument();
    expect(screen.getByText("media.tooltip.originalUploadSize")).toBeInTheDocument();
    expect(screen.getByText("2 KiB")).toBeInTheDocument();
    expect(screen.getByText('media.variantKind.original:{"defaultValue":"original"}')).toBeInTheDocument();
    expect(screen.getByText("900 B")).toBeInTheDocument();
    expect(screen.getByText('media.variantKind.thumbnail:{"defaultValue":"thumbnail"}')).toBeInTheDocument();
    expect(screen.getByText("100 B")).toBeInTheDocument();
  });

  it("keeps the modified date reachable in the compact row", () => {
    const item = makeItem("in_use");
    item.created_at = "2024-01-02T03:04:05Z";
    renderRow(item);

    const modifiedDates = screen.getAllByText(item.created_at);
    expect(modifiedDates.some((element) => element.classList.contains("md:hidden"))).toBe(true);
  });

  it("renders a plain (non-interactive) size when there are no details to show", () => {
    const item = makeItem("in_use");
    item.source_size_bytes = null;
    item.stored_size_bytes = buildByteSize(1024);
    item.variants = [];
    renderRow(item);

    const sizeText = screen.getByText("1 KiB");
    expect(sizeText.closest("[data-state]")).toBeNull();
  });
});

describe("MediaTableRow action buttons", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not render a '…' actions menu button", () => {
    renderRow(makeItem("in_use"));

    expect(screen.queryByRole("button", { name: /media.columns.actions/i })).not.toBeInTheDocument();
  });

  it("calls onDownload when the download icon button is clicked", async () => {
    const user = userEvent.setup();
    const onDownload = vi.fn();
    const item = makeItem("unreferenced");
    renderRow(item, { onDownload });

    await user.click(screen.getByRole("button", { name: "media.actions.download" }));

    expect(onDownload).toHaveBeenCalledWith(item);
  });
});

describe("MediaTableRow — in-use guard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a disabled delete button for healthy (in-use) items", () => {
    renderRow(makeItem("in_use"));

    expect(screen.getByRole("button", { name: "media.actions.delete" })).toBeDisabled();
  });

  it("calls onDelete when delete is clicked for orphaned_storage item", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    renderRow(makeItem("unreferenced"), { onDelete });

    await user.click(screen.getByRole("button", { name: "media.actions.delete" }));

    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ status: "unreferenced" }));
  });

  it("calls onDelete when delete is clicked for pending item", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    renderRow(makeItem("temporary"), { onDelete });

    await user.click(screen.getByRole("button", { name: "media.actions.delete" }));

    expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ status: "temporary" }));
  });

  it("does not call onDelete when the delete button is disabled", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    renderRow(makeItem("in_use"), { onDelete });

    const deleteButton = screen.getByRole("button", { name: "media.actions.delete" });
    await user.click(deleteButton);

    expect(onDelete).not.toHaveBeenCalled();
  });
});
