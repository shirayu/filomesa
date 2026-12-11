import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { TooltipProvider } from "@/components/ui/tooltip";
import { MyMediaPage } from "@/pages/media";
import { createMockUseAuth, mockAuthenticatedUser } from "@/test/mocks/auth";
import { createApiSuccess, createMockMediaItem, createMockMediaListResponse } from "@/test/mocks/media";
import * as apiSdk from "@/types/api/sdk.gen";
import type { MediaResponseItem } from "@/types/api/types.gen";

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, string | number>) => {
      if (params && Object.keys(params).length > 0) {
        return `${key}:${JSON.stringify(params)}`;
      }
      return key;
    },
  }),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

vi.mock("@/types/api/sdk.gen", () => ({
  listUserMediaApiMediaGet: vi.fn(),
  deleteUserMediaApiMediaDeletionsPost: vi.fn(),
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn(),
  cleanupUserMediaApiMediaCleanupPost: vi.fn(),
  getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

const mockMediaItem = (overrides: Partial<MediaResponseItem> = {}): MediaResponseItem => createMockMediaItem(overrides);

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <ModalActivityProvider>
      <TooltipProvider>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <MyMediaPage />
          </MemoryRouter>
        </QueryClientProvider>
      </TooltipProvider>
    </ModalActivityProvider>,
  );
}

describe("MyMediaPage Basic UI and Filters", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should render lists and summary cards correctly on mount", async () => {
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse()));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("media.title")).toBeInTheDocument();
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    expect(mockList).toHaveBeenCalledWith(
      expect.objectContaining({
        query: { status: undefined, purpose: undefined, sort: "created_desc", limit: 50, cursor: undefined },
      }),
    );
  });

  it("should refetch items when filter options are changed", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ items: [] })));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("media.title")).toBeInTheDocument();
    });

    // Change status filter
    await user.click(screen.getByRole("button", { name: "media.filter.statusLabel" }));
    await user.click(screen.getByRole("menuitemradio", { name: "media.status.in_use" }));

    await waitFor(() => {
      expect(mockList).toHaveBeenLastCalledWith(
        expect.objectContaining({
          query: { status: "in_use", purpose: undefined, sort: "created_desc", limit: 50, cursor: undefined },
        }),
      );
    });

    // Change purpose filter
    await user.click(screen.getByRole("button", { name: "media.filter.purposeLabel" }));
    await user.click(screen.getByRole("menuitemradio", { name: "media.purpose.vision" }));

    await waitFor(() => {
      expect(mockList).toHaveBeenLastCalledWith(
        expect.objectContaining({
          query: { status: "in_use", purpose: "vision", sort: "created_desc", limit: 50, cursor: undefined },
        }),
      );
    });

    // Change sort by clicking the size column header
    await user.click(screen.getByRole("button", { name: "media.columns.size" }));

    await waitFor(() => {
      expect(mockList).toHaveBeenLastCalledWith(
        expect.objectContaining({
          query: { status: "in_use", purpose: "vision", sort: "size_desc", limit: 50, cursor: undefined },
        }),
      );
    });
  });

  it("should open the lightbox with the original image even when preview_url is missing", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    const itemWithoutPreview = mockMediaItem({
      purpose: "vision",
      preview_url: undefined,
      download_url: "/download-only.jpg",
    });
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ items: [itemWithoutPreview] })));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Click preview thumbnail button
    const previewBtn = screen.getByRole("button", { name: /media\.thumbnail\.preview/i });
    await user.click(previewBtn);

    expect(screen.getByRole("img", { name: "test-image.png" })).toHaveAttribute("src", "/download-only.jpg");
  });

  it("should trigger refetch when refresh button is clicked", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ items: [] })));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("media.title")).toBeInTheDocument();
    });

    const refreshBtn = screen.getByRole("button", { name: "common.actions.refresh" });
    await user.click(refreshBtn);

    expect(mockList).toHaveBeenCalledTimes(2);
  });

  it("should trigger fetchNextPage when table requests next page", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ next_cursor: "cursor-2" })));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Expect hasNextPage is true, button "media.loadMore" is shown
    const loadMoreBtn = screen.getByRole("button", { name: "media.loadMore" });
    await user.click(loadMoreBtn);

    // Initial load call + fetch next page call = 2 calls
    expect(mockList).toHaveBeenCalledTimes(2);
    expect(mockList).toHaveBeenLastCalledWith(
      expect.objectContaining({
        query: expect.objectContaining({ cursor: "cursor-2" }),
      }),
    );
  });
});
