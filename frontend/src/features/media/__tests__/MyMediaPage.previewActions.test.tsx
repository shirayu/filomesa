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

describe("MyMediaPage Preview and References Actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should preview the original image in the lightbox and reset preview state on close", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    const item = mockMediaItem({ download_url: "/download-url-exists.jpg" });
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ items: [item] })));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Click preview thumbnail to open the lightbox
    const previewBtn = screen.getByRole("button", { name: /media\.thumbnail\.preview/i });
    await user.click(previewBtn);

    // Expect lightbox image to be rendered with the original (download) URL
    const imgEl = screen.getByRole("img", { name: "test-image.png" });
    expect(imgEl).toHaveAttribute("src", "/download-url-exists.jpg");

    // Close lightbox using Escape key
    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(imgEl).not.toBeInTheDocument();
    });
  });

  it("should open the references dialog from the status badge and fetch references only when opened", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    const item = mockMediaItem({ status: "in_use", referenced_session_count: 1 });
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse({ items: [item] })));

    const mockReferences = vi.mocked(apiSdk.getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet);
    mockReferences.mockResolvedValue(createApiSuccess({ items: [] }));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    expect(mockReferences).not.toHaveBeenCalled();

    const statusBadge = screen.getByRole("button", { name: /media\.actions\.viewReferencesLabel/i });
    await user.click(statusBadge);

    await waitFor(() => {
      expect(mockReferences).toHaveBeenCalledWith(
        expect.objectContaining({ path: { media_asset_id: item.media_asset_id } }),
      );
    });
  });
});
