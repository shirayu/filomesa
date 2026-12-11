import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useSystemSettings } from "@/hooks/resources/useSettings";
import { usePageTitle } from "@/hooks/usePageTitle";
import { createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { trustedDurationSeconds } from "@/types/semantic-types.gen";
import { settings } from "./adminSettings.testUtils";
import { AdminInfoPage } from "./info";

const mockChatStreamingMutateAsync = vi.hoisted(() => vi.fn());
const mockMaintenanceMutateAsync = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/resources/useSettings", () => ({
  useSystemSettings: vi.fn(),
  useUpdateMaintenanceSettings: vi.fn(() => ({ isPending: false, mutateAsync: mockMaintenanceMutateAsync })),
  useUpdateChatStreamingSettings: vi.fn(() => ({ isPending: false, mutateAsync: mockChatStreamingMutateAsync })),
}));

vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));

describe("AdminInfoPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockChatStreamingMutateAsync.mockResolvedValue(settings);
    mockMaintenanceMutateAsync.mockResolvedValue(settings.maintenance);
    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, never>(settings),
    );
  });

  it("keeps maintenance scheduler and job details read-only on Server Configuration", () => {
    render(<AdminInfoPage />);

    expect(usePageTitle).toHaveBeenCalledWith("Server Configuration");
    expect(screen.getByText("CORS Settings")).toBeInTheDocument();
    expect(screen.getByText("Database Settings")).toBeInTheDocument();
    expect(screen.getByText("Authentication Settings")).toBeInTheDocument();
    expect(screen.getByText("Security Headers")).toBeInTheDocument();
    expect(screen.getByText("Maintenance Scheduler")).toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "Abort Persistence Timeout (seconds)" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "Batch Limit" })).not.toBeInTheDocument();
    expect(screen.queryByText("Maintenance Execution Limits")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });

  it("flags an access session lifetime that differs from the 3600s default", () => {
    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, never>({
        ...settings,
        auth: { ...settings.auth, access_session_expire_seconds: trustedDurationSeconds(150) },
      }),
    );
    render(<AdminInfoPage />);

    expect(screen.getByText("Differs from the default (3600 seconds)")).toBeInTheDocument();
  });

  it("does not flag the default access session lifetime", () => {
    render(<AdminInfoPage />);

    expect(screen.queryByText(/Differs from the default/)).not.toBeInTheDocument();
  });
});
