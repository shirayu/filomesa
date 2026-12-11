import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useUserMediaModule from "@/features/media/hooks/useUserMedia";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import type { MediaCleanupResponse, MediaDeleteResponse } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import { MyMediaPage } from "../media";

vi.mock("@/features/media/hooks/useUserMedia", () => ({
  useUserMedia: vi.fn(),
  useDeleteMedia: vi.fn(),
  useDeletePendingMedia: vi.fn(),
  useCleanupMedia: vi.fn(),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

describe("MyMediaPage admin media link", () => {
  const mockUseUserMedia = vi.mocked(useUserMediaModule.useUserMedia);
  const mockUseAuth = vi.mocked(useAuthModule.useAuth);

  beforeEach(() => {
    vi.clearAllMocks();
    const userMediaResult = {
      items: [],
      summary: undefined,
      isLoading: false,
      error: null,
      fetchNextPage: vi.fn(),
      hasNextPage: false,
      isFetchingNextPage: false,
      refetch: vi.fn(),
    } satisfies ReturnType<typeof useUserMediaModule.useUserMedia>;
    mockUseUserMedia.mockReturnValue(userMediaResult);
    vi.mocked(useUserMediaModule.useDeleteMedia).mockReturnValue(
      createMockMutationResult<MediaDeleteResponse, Error, MediaAssetId[]>(),
    );
    vi.mocked(useUserMediaModule.useDeletePendingMedia).mockReturnValue(
      createMockMutationResult<MediaDeleteResponse, Error, MediaAssetId[]>(),
    );
    vi.mocked(useUserMediaModule.useCleanupMedia).mockReturnValue(
      createMockMutationResult<MediaCleanupResponse, Error, boolean>(),
    );
  });

  it("shows the admin media link for admin users", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        user: { id: buildUserId("admin"), username: "admin", email: null, role: "admin", is_active: true },
        isAuthenticated: true,
      }),
    );

    render(<MyMediaPage />);

    expect(screen.getByRole("link", { name: /Admin Media/ })).toBeInTheDocument();
  });

  it("hides the admin media link for non-admin users", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        user: { id: buildUserId("user"), username: "user", email: null, role: "user", is_active: true },
        isAuthenticated: true,
      }),
    );

    render(<MyMediaPage />);

    expect(screen.queryByRole("link", { name: /Admin Media/ })).not.toBeInTheDocument();
  });
});
