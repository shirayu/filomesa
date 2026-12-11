import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModalActivityProvider } from "@/components/ui/modal-activity";
import { TooltipProvider } from "@/components/ui/tooltip";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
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
import { CLIENT_ERROR_CODE } from "@/types/errors";

const { mockToastError, mockToastInfo, mockToastSuccess, mockToastWarning } = vi.hoisted(() => ({
  mockToastError: vi.fn(),
  mockToastInfo: vi.fn(),
  mockToastSuccess: vi.fn(),
  mockToastWarning: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    error: mockToastError,
    info: mockToastInfo,
    success: mockToastSuccess,
    warning: mockToastWarning,
  },
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }),
}));

const CLIENT_REASON_FIXTURE: Record<string, string> = {
  [CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE]: "Media deletion returned an empty response. Please try again.",
  [CLIENT_ERROR_CODE.MEDIA_CLEANUP_EMPTY_RESPONSE]: "Media cleanup returned an empty response. Please try again.",
};

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, string | number>) => {
      if (CLIENT_REASON_FIXTURE[key]) return CLIENT_REASON_FIXTURE[key];
      if (params && Object.keys(params).length > 0) {
        return `${key}:${JSON.stringify(params)}`;
      }
      return key;
    },
  }),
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

function NotificationHistoryProbe() {
  const history = useNotificationHistory();
  const item = history[0];
  return (
    <output
      data-testid="notification-history"
      data-history-code={item?.error?.code}
      data-history-message={item?.message}
      data-history-reason={item?.error?.reason}
      data-history-source={item?.source}
    >
      {history.length}
    </output>
  );
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <NotificationProvider>
      <ModalActivityProvider>
        <TooltipProvider>
          <QueryClientProvider client={queryClient}>
            <MemoryRouter>
              <MyMediaPage />
            </MemoryRouter>
          </QueryClientProvider>
        </TooltipProvider>
      </ModalActivityProvider>
      <NotificationHistoryProbe />
    </NotificationProvider>,
  );
}

const readHistory = () => screen.getByTestId("notification-history");

type EmptyResponseScenario = {
  name: string;
  item: Partial<MediaResponseItem>;
  actionName: string | RegExp;
  confirmName: string;
  expectedCode: string;
  expectedMessage: string;
  reject: (rawDetail: string) => void;
};

const EMPTY_RESPONSE_SCENARIOS: EmptyResponseScenario[] = [
  {
    name: "delete",
    item: { status: "unreferenced" },
    actionName: "media.actions.delete",
    confirmName: "media.dialogs.deleteMedia.confirm",
    expectedCode: CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE,
    expectedMessage: CLIENT_REASON_FIXTURE[CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE],
    reject: (rawDetail) => {
      vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost).mockResolvedValue(createApiFailure(rawDetail));
    },
  },
  {
    name: "pending delete",
    item: { status: "temporary" },
    actionName: "media.actions.delete",
    confirmName: "media.dialogs.deletePending.confirm",
    expectedCode: CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE,
    expectedMessage: CLIENT_REASON_FIXTURE[CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE],
    reject: (rawDetail) => {
      vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost).mockResolvedValue(createApiFailure(rawDetail));
    },
  },
  {
    name: "cleanup unused",
    item: { status: "unreferenced", media_asset_id: buildMediaAssetId("cleanup-unused-1") },
    actionName: /media\.actions\.cleanupUnused/i,
    confirmName: "media.dialogs.cleanupUnused.confirm",
    expectedCode: CLIENT_ERROR_CODE.MEDIA_CLEANUP_EMPTY_RESPONSE,
    expectedMessage: CLIENT_REASON_FIXTURE[CLIENT_ERROR_CODE.MEDIA_CLEANUP_EMPTY_RESPONSE],
    reject: (rawDetail) => {
      vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost).mockResolvedValue(createApiFailure(rawDetail));
    },
  },
  {
    name: "cleanup pending",
    item: { status: "temporary", media_asset_id: buildMediaAssetId("cleanup-pending-1") },
    actionName: /media\.actions\.cleanupPending/i,
    confirmName: "media.dialogs.cleanupPending.confirm",
    expectedCode: CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE,
    expectedMessage: CLIENT_REASON_FIXTURE[CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE],
    reject: (rawDetail) => {
      vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost).mockResolvedValue(createApiFailure(rawDetail));
    },
  },
];

describe("MyMediaPage notification integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it.each(EMPTY_RESPONSE_SCENARIOS)(
    "reports one safe toast and history reason for $name empty responses",
    async (scenario) => {
      const user = userEvent.setup();
      const rawDetail = `raw-media-detail-${scenario.item.media_asset_id ?? "asset-1"}`;
      vi.mocked(apiSdk.listUserMediaApiMediaGet).mockResolvedValue(
        createApiSuccess(
          createMockMediaListResponse({
            items: [scenario.item].map((item) => createMockMediaItem(item)),
            summary: scenario.name.includes("pending")
              ? { temporary_count: 1, in_use_count: 0, unreferenced_count: 0 }
              : undefined,
          }),
        ),
      );
      scenario.reject(rawDetail);

      renderPage();

      await waitFor(() => expect(screen.getByText("test-image.png")).toBeInTheDocument());
      await user.click(screen.getByRole("button", { name: scenario.actionName }));
      await user.click(screen.getByRole("button", { name: scenario.confirmName }));

      await waitFor(() => expect(mockToastError).toHaveBeenCalledTimes(1));
      await waitFor(() => expect(readHistory()).toHaveTextContent("1"));

      expect(mockToastError).toHaveBeenCalledWith(scenario.expectedMessage, expect.anything());
      expect(mockToastSuccess).not.toHaveBeenCalled();
      expect(readHistory()).toHaveAttribute("data-history-source", "media");
      expect(readHistory()).toHaveAttribute("data-history-message", scenario.expectedMessage);
      expect(readHistory()).toHaveAttribute("data-history-code", scenario.expectedCode);
      expect(readHistory()).toHaveAttribute("data-history-reason", scenario.expectedMessage);
      expect(JSON.stringify(mockToastError.mock.calls)).not.toContain(rawDetail);
      expect(readHistory().outerHTML).not.toContain(rawDetail);
    },
  );
});
