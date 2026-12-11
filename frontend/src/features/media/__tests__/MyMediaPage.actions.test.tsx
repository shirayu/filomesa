import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { TooltipProvider } from "@/components/ui/tooltip";
import { MyMediaPage } from "@/pages/media";
import { createMockUseAuth, mockAuthenticatedUser } from "@/test/mocks/auth";
import {
  createApiFailure,
  createApiSuccess,
  createMockMediaItem,
  createMockMediaListResponse,
} from "@/test/mocks/media";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import * as apiSdk from "@/types/api/sdk.gen";
import type { MediaResponseItem } from "@/types/api/types.gen";

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, string | number>) => {
      if (params && Object.keys(params).length > 0) {
        return `${key}:${JSON.stringify(params)}`;
      }
      return key;
    },
  }),
}));

const mockNotify = vi.fn();
const mockHandleApiError = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify }),
  useChatNotificationScope: () => undefined,
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleApiError }),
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

const { mockDownloadUrl } = vi.hoisted(() => ({ mockDownloadUrl: vi.fn() }));

vi.mock("@/lib/downloadFile", () => ({
  downloadUrl: mockDownloadUrl,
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

describe("MyMediaPage Actions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should download item when download action is triggered", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(createApiSuccess(createMockMediaListResponse()));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Click download button in dropdown
    const downloadBtn = screen.getByRole("button", { name: "media.actions.download" });
    await user.click(downloadBtn);

    expect(mockDownloadUrl).toHaveBeenCalledWith("/download-1");
  });

  it("should delete item successfully through confirm dialog", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(createMockMediaListResponse({ items: [mockMediaItem({ status: "unreferenced" })] })),
    );

    const mockDelete = vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost);
    mockDelete.mockResolvedValue(createApiSuccess({ deleted_asset_ids: [mockMediaItem().media_asset_id] }));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Click delete action to show dialog
    const deleteBtn = screen.getByRole("button", { name: "media.actions.delete" });
    await user.click(deleteBtn);

    // Dialog is visible
    expect(screen.getByText("media.dialogs.deleteMedia.title")).toBeInTheDocument();

    // Click confirm in dialog
    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.deleteMedia.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockDelete).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { media_asset_ids: [mockMediaItem().media_asset_id] },
        }),
      );
      expect(mockNotify).toHaveBeenCalledWith({
        kind: "user-message",
        level: "success",
        source: "media",
        message: "media.success.deleted",
      });
    });
  });

  it("should delete pending item successfully through confirm dialog", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(createMockMediaListResponse({ items: [mockMediaItem({ status: "temporary" })] })),
    );

    const mockDeletePending = vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost);
    mockDeletePending.mockResolvedValue(createApiSuccess({ deleted_asset_ids: [mockMediaItem().media_asset_id] }));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    // Click delete action
    const deleteBtn = screen.getByRole("button", { name: "media.actions.delete" });
    await user.click(deleteBtn);

    // Confirm dialog
    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.deletePending.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockDeletePending).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { media_asset_ids: [mockMediaItem().media_asset_id] },
        }),
      );
      expect(mockNotify).toHaveBeenCalledWith({
        kind: "user-message",
        level: "success",
        source: "media",
        message: "media.success.deleted",
      });
    });
  });

  it("should show deleteInUse error toast when media is in use", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(createMockMediaListResponse({ items: [mockMediaItem({ status: "unreferenced" })] })),
    );

    const mockDelete = vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost);
    mockDelete.mockRejectedValue({
      detail: "Media in use",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.media.mediaInUse",
      category: "media",
      workflow_error_policy: null,
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    const deleteBtn = screen.getByRole("button", { name: "media.actions.delete" });
    await user.click(deleteBtn);

    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.deleteMedia.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockHandleApiError).toHaveBeenCalledWith(
        expect.anything(),
        "media.errors.deleteInUse",
        undefined,
        "client-coded",
      );
    });
  });

  it("should show general delete error toast when delete fails for other reasons", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(createMockMediaListResponse({ items: [mockMediaItem({ status: "unreferenced" })] })),
    );

    const mockDelete = vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost);
    mockDelete.mockRejectedValue(new Error("Database offline"));

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("test-image.png")).toBeInTheDocument();
    });

    const deleteBtn = screen.getByRole("button", { name: "media.actions.delete" });
    await user.click(deleteBtn);

    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.deleteMedia.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockHandleApiError).toHaveBeenCalledWith(
        expect.any(Error),
        "media.errors.deleteFailed",
        undefined,
        "client-coded",
      );
    });
  });

  it("should cleanup unused media successfully through bulk actions", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(
        createMockMediaListResponse({
          items: [mockMediaItem({ status: "unreferenced", media_asset_id: buildMediaAssetId("orphaned-1") })],
        }),
      ),
    );

    const mockCleanup = vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost);
    mockCleanup.mockResolvedValue(createApiSuccess({ deleted_count: 1, skipped_count: 0, next_cursor: null }));

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i })).toBeInTheDocument();
    });

    // Trigger cleanup unused action
    const cleanupBtn = screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i });
    await user.click(cleanupBtn);

    // Confirm dialog
    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.cleanupUnused.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockCleanup).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { delete_expired_pending: false },
        }),
      );
      expect(mockNotify).toHaveBeenCalledWith({
        kind: "user-message",
        level: "success",
        source: "media",
        message: 'media.success.cleaned:{"count":1}',
      });
    });
  });

  it("should cleanup pending temporary media successfully through bulk actions", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(
        createMockMediaListResponse({
          items: [mockMediaItem({ status: "temporary", media_asset_id: buildMediaAssetId("pending-1") })],
          summary: { temporary_count: 1, in_use_count: 0, unreferenced_count: 0 },
        }),
      ),
    );

    const mockDeletePending = vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost);
    mockDeletePending.mockResolvedValue(createApiSuccess({ deleted_asset_ids: [buildMediaAssetId("pending-1")] }));

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /media\.actions\.cleanupPending/i })).toBeInTheDocument();
    });

    const cleanupBtn = screen.getByRole("button", { name: /media\.actions\.cleanupPending/i });
    await user.click(cleanupBtn);

    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.cleanupPending.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockDeletePending).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { media_asset_ids: [buildMediaAssetId("pending-1")] },
        }),
      );
      expect(mockNotify).toHaveBeenCalledWith({
        kind: "user-message",
        level: "success",
        source: "media",
        message: 'media.success.cleaned:{"count":1}',
      });
    });
  });

  it("should show cleanupFailed toast if bulk cleanup fails", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(
        createMockMediaListResponse({
          items: [mockMediaItem({ status: "unreferenced", media_asset_id: buildMediaAssetId("orphaned-1") })],
        }),
      ),
    );

    const mockCleanup = vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost);
    mockCleanup.mockRejectedValue(new Error("Cleanup service offline"));

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i })).toBeInTheDocument();
    });

    const cleanupBtn = screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i });
    await user.click(cleanupBtn);

    const confirmBtn = screen.getByRole("button", { name: "media.dialogs.cleanupUnused.confirm" });
    await user.click(confirmBtn);

    await waitFor(() => {
      expect(mockHandleApiError).toHaveBeenCalledWith(
        expect.any(Error),
        "media.errors.cleanupFailed",
        undefined,
        "client-coded",
      );
    });
  });

  it("should report the closed cleanup code when cleanup returns an empty response", async () => {
    const user = userEvent.setup();
    const mockList = vi.mocked(apiSdk.listUserMediaApiMediaGet);
    mockList.mockResolvedValue(
      createApiSuccess(
        createMockMediaListResponse({
          items: [mockMediaItem({ status: "unreferenced", media_asset_id: buildMediaAssetId("orphaned-1") })],
        }),
      ),
    );
    vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost).mockResolvedValue(createApiFailure("Empty cleanup response"));

    renderPage();

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i })).toBeInTheDocument(),
    );
    await user.click(screen.getByRole("button", { name: /media\.actions\.cleanupUnused/i }));
    await user.click(screen.getByRole("button", { name: "media.dialogs.cleanupUnused.confirm" }));

    await waitFor(() => {
      expect(mockHandleApiError).toHaveBeenCalledTimes(1);
      expect(mockHandleApiError).toHaveBeenCalledWith(
        expect.anything(),
        "media.errors.cleanupFailed",
        undefined,
        "client-coded",
      );
    });
    expect(mockNotify).not.toHaveBeenCalled();
  });
});
