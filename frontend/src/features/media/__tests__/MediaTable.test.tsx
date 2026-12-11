import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { MediaTable } from "@/features/media/components/MediaTable";
import { createMockMediaItem } from "@/test/mocks/media";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import type { MediaPurpose, MediaResponseItem, MediaSortOrder, UserMediaItemStatus } from "@/types/api/types.gen";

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

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: (v: string) => v }),
}));

function makeItem(status: MediaResponseItem["status"]): MediaResponseItem {
  return createMockMediaItem({
    status,
    state: status === "temporary" ? "temporary" : "persistent",
    display_name: "photo.jpg",
    content_type: "image/jpeg",
    expires_at: null,
    preview_url: "/api/media/assets/id/content?representation=preview",
    download_url: "/api/media/assets/id/content?representation=download",
    referenced_session_count: status === "in_use" ? 2 : 0,
    image_properties: null,
  });
}

function renderTable(
  items: MediaResponseItem[],
  overrides: {
    sort?: MediaSortOrder;
    onSortChange?: (sort: MediaSortOrder) => void;
    status?: UserMediaItemStatus | null;
    onStatusChange?: (status: UserMediaItemStatus | null) => void;
    purpose?: MediaPurpose | null;
    onPurposeChange?: (purpose: MediaPurpose | null) => void;
    isLoading?: boolean;
    error?: unknown;
  } = {},
) {
  return render(
    <TooltipProvider>
      <MediaTable
        items={items}
        isLoading={overrides.isLoading ?? false}
        error={overrides.error ?? null}
        pagination={{ hasNextPage: false, isFetchingNextPage: false, onFetchNextPage: vi.fn() }}
        sortFilters={{
          sort: overrides.sort ?? "created_desc",
          onSortChange: overrides.onSortChange ?? vi.fn(),
          status: overrides.status ?? null,
          onStatusChange: overrides.onStatusChange ?? vi.fn(),
          purpose: overrides.purpose ?? null,
          onPurposeChange: overrides.onPurposeChange ?? vi.fn(),
        }}
        rowActions={{
          onPreview: vi.fn(),
          onDownload: vi.fn(),
          onDelete: vi.fn(),
          onViewReferences: vi.fn(),
          formatDisplay: (v) => v,
        }}
      />
    </TooltipProvider>,
    { wrapper: MemoryRouter },
  );
}

it("renders one row per item", () => {
  renderTable([makeItem("in_use"), { ...makeItem("unreferenced"), media_asset_id: buildMediaAssetId("asset-2") }]);

  expect(screen.getAllByText("photo.jpg")).toHaveLength(2);
});

it("keeps a local horizontal scroll surface for the media inventory", () => {
  renderTable([makeItem("in_use")]);

  const table = screen.getByRole("table", { name: "media.tableLabel" });
  const container = table.closest('[data-slot="table-container"]');
  expect(table).toHaveClass("min-w-max");
  expect(table).not.toHaveClass("table-fixed");
  expect(container).toHaveClass("overflow-x-auto");
  expect(container).not.toHaveClass("overflow-auto", "overflow-y-auto", "overflow-y-scroll");
  expect(container).toHaveAttribute("data-responsive-mode", "scroll");
});

describe("MediaTable header stays visible across load states", () => {
  it("keeps the filterable/sortable header while loading", () => {
    renderTable([], { isLoading: true });

    expect(screen.getByRole("button", { name: /media\.filter\.statusLabel/i })).toBeInTheDocument();
    expect(screen.getByText("media.loading")).toBeInTheDocument();
  });

  it("keeps the filterable/sortable header on error", () => {
    renderTable([], { error: new Error("boom") });

    expect(screen.getByRole("button", { name: /media\.filter\.statusLabel/i })).toBeInTheDocument();
    expect(screen.getByText("media.loadError")).toBeInTheDocument();
  });

  it("keeps the filterable/sortable header when there are no items", () => {
    renderTable([]);

    expect(screen.getByRole("button", { name: /media\.filter\.statusLabel/i })).toBeInTheDocument();
  });
});

describe("MediaTable empty states", () => {
  it("guides an empty library to the chat without a clear-filters button", () => {
    renderTable([]);

    expect(screen.getByText("media.emptyLibrary.message")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "media.emptyLibrary.openChat" })).toHaveAttribute("href", "/chat");
    expect(screen.queryByRole("button", { name: "media.emptyFiltered.clear" })).not.toBeInTheDocument();
  });

  it.each([
    ["status only", "in_use", null],
    ["purpose only", null, "vision"],
    ["status and purpose", "unreferenced", "audio"],
  ] as const)("shows filtered guidance when filtering by %s", (_label, status, purpose) => {
    renderTable([], { status, purpose });

    expect(screen.getByText("media.emptyFiltered.message")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "media.emptyFiltered.clear" })).toBeInTheDocument();
    expect(screen.queryByText("media.emptyLibrary.message")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "media.emptyLibrary.openChat" })).not.toBeInTheDocument();
  });

  it("does not treat a sort change as filtering", () => {
    renderTable([], { sort: "name_asc" });

    expect(screen.getByText("media.emptyLibrary.message")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "media.emptyFiltered.clear" })).not.toBeInTheDocument();
  });

  it("clears both filters from the clear button", async () => {
    const onStatusChange = vi.fn();
    const onPurposeChange = vi.fn();
    renderTable([], { status: "in_use", purpose: "vision", onStatusChange, onPurposeChange });

    await userEvent.click(screen.getByRole("button", { name: "media.emptyFiltered.clear" }));

    expect(onStatusChange).toHaveBeenCalledExactlyOnceWith(null);
    expect(onPurposeChange).toHaveBeenCalledExactlyOnceWith(null);
  });
});

describe("MediaTable pagination", () => {
  it("shows the load more button when hasNextPage is true", () => {
    render(
      <TooltipProvider>
        <MediaTable
          items={[makeItem("in_use")]}
          isLoading={false}
          error={null}
          pagination={{ hasNextPage: true, isFetchingNextPage: false, onFetchNextPage: vi.fn() }}
          sortFilters={{
            sort: "created_desc",
            onSortChange: vi.fn(),
            status: null,
            onStatusChange: vi.fn(),
            purpose: null,
            onPurposeChange: vi.fn(),
          }}
          rowActions={{
            onPreview: vi.fn(),
            onDownload: vi.fn(),
            onDelete: vi.fn(),
            onViewReferences: vi.fn(),
            formatDisplay: (v) => v,
          }}
        />
      </TooltipProvider>,
    );

    expect(screen.getByRole("button", { name: "media.loadMore" })).toBeInTheDocument();
  });

  it("does not show the load more button when hasNextPage is false", () => {
    renderTable([makeItem("in_use")]);

    expect(screen.queryByRole("button", { name: "media.loadMore" })).not.toBeInTheDocument();
  });
});
